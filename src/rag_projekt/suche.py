"""Semantische Suche: findet zu einer Frage die inhaltlich passendsten Abschnitte.

Ein Embedding-Modell wandelt jeden Text in einen Vektor (eine Liste von Zahlen) um.
Texte mit ähnlicher Bedeutung bekommen ähnliche Vektoren. Die Ähnlichkeit messen wir
mit der Kosinus-Ähnlichkeit; weil alle Vektoren auf Länge 1 normiert sind, ist das
einfach das Skalarprodukt.

Für ein paar hundert Abschnitte reicht dafür NumPy. Eine Vektordatenbank
(z. B. Chroma oder FAISS) lohnt sich erst bei sehr vielen Abschnitten.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sentence_transformers import CrossEncoder, SentenceTransformer

from rag_projekt.bm25 import BM25
from rag_projekt.dokument import Dokument
from rag_projekt.register import Eintrag, erweitere_frage, lade_register, stichwoerter

MODELL = "intfloat/multilingual-e5-base"
RERANKER = "BAAI/bge-reranker-v2-m3"
KANDIDATEN = 20  # so viele Treffer der Vektorsuche sortiert der Reranker neu
SYNONYM_MODI = ("frage", "abschnitte", "beide")  # siehe register.py
DATEN_ORDNER = Path(__file__).resolve().parents[2] / "daten"


RRF_K = 60  # Standardwert aus Cormack u. a. (2009), bewusst nicht am Holdout eingestellt


@dataclass
class Treffer:
    abschnitt: Dokument
    aehnlichkeit: float  # höher = passender; Kosinus, RRF-Punktzahl (mehrere Ranglisten) oder Reranker-Wert


def _plaetze(werte: np.ndarray) -> np.ndarray:
    """Platz jedes Werts, der höchste = 1. Gleiche Werte teilen sich den Platz (1, 2, 2, 4)."""
    return (werte[None, :] > werte[:, None]).sum(axis=1) + 1


def _rrf(werte_je_liste: list[np.ndarray]) -> np.ndarray:
    """Reciprocal Rank Fusion: verbindet mehrere Ranglisten nur über die Plätze.

    Die Werte der Listen sind nicht vergleichbar (Kosinus Frage ↔ Text, Kosinus Frage ↔
    Beispielfrage, BM25-Punkte). Punktzahl je Abschnitt = Summe über alle Listen von
    1/(k + Platz in dieser Liste), mit dem üblichen k = 60.
    """
    return sum(1 / (RRF_K + _plaetze(werte)) for werte in werte_je_liste)


def _passage_text(abschnitt: Dokument, register: list[Eintrag] | None = None, gliederung: bool = False) -> str:
    """Der Text, der eingebettet wird. e5-Modelle erwarten die Vorsilbe "passage: "."""
    kopf = f"passage: {abschnitt.quelle} {abschnitt.titel}"
    if gliederung and abschnitt.gliederung:
        kopf = f"{kopf}\n{abschnitt.gliederung}"
    text = f"{kopf}\n{abschnitt.text}"
    woerter = stichwoerter(abschnitt, register) if register else []
    return f"{text}\nStichwörter: {', '.join(woerter)}" if woerter else text


class Suche:
    def __init__(
        self,
        abschnitte: list[Dokument],
        modell_name: str = MODELL,
        cache_ordner: Path = DATEN_ORDNER,
        synonyme: str | None = None,
        register: list[Eintrag] | None = None,
        umformulierer: Callable[[str], str] | None = None,
        beispielfragen: dict[str, list[str]] | None = None,
        reranker: str | None = None,
        stichwortsuche: bool = False,
        gliederung: bool = False,
    ):
        """
        umformulierer: übersetzt die Frage vor der Suche in Gesetzessprache (siehe anreicherung.py);
            gesucht wird mit Originalfrage plus Umformulierung.
        beispielfragen: Laienfragen je Abschnitt (Schlüssel: Quelle). Jede bekommt einen eigenen
            Vektor; die beste davon bestimmt den Platz des Abschnitts in einer zweiten Rangliste,
            die mit der Text-Rangliste verschmolzen wird (siehe _rrf).
        stichwortsuche: BM25 über Quelle, Titel und Text als weitere Rangliste in der RRF
            (siehe bm25.py); hilft bei seltenen, exakten Fachwörtern.
        gliederung: Lage des Abschnitts im Gesetz (z. B. "Mietverhältnisse über Wohnraum ›
            Beendigung des Mietverhältnisses") als eigene Zeile in den eingebetteten Text
            ("Contextual Retrieval"). Wirkt nur auf die Text-Rangliste, nicht auf Beispielfragen.
        reranker: Name eines Cross-Encoder-Modells. Es liest Frage und Abschnitt gemeinsam und
            sortiert die besten KANDIDATEN Treffer der Vektorsuche neu (genauer, aber langsamer).
        """
        if synonyme not in (None, *SYNONYM_MODI):
            raise ValueError(f"Unbekannter Synonym-Modus: {synonyme}")
        if synonyme and register is None:
            register = lade_register()
        self.abschnitte = abschnitte
        self.modell = SentenceTransformer(modell_name, device="cpu")
        self._frage_register = register if synonyme in ("frage", "beide") else None
        self.umformulierer = umformulierer
        self.letzte_anfrage = ""  # der zuletzt tatsächlich gesuchte Text, für die Auswertung
        self.letzte_naehe: dict[str, float] = {}  # bester Kosinus je Rangliste, für "nichts gefunden"
        self.reranker = CrossEncoder(reranker, device="cpu") if reranker else None
        abschnitt_register = register if synonyme in ("abschnitte", "beide") else None
        self._cache_ordner = cache_ordner
        self._cache_name = modell_name.replace("/", "_")
        texte = [_passage_text(a, abschnitt_register, gliederung) for a in abschnitte]
        self.vektoren = self._lade_oder_berechne(texte)
        self.bm25 = BM25([f"{a.quelle} {a.titel}\n{a.text}" for a in abschnitte]) if stichwortsuche else None

        # Beispielfragen: alle in einer Liste, dazu je Frage die Nummer ihres Abschnitts
        self.frage_vektoren, self.frage_abschnitt = None, None
        if beispielfragen:
            paare = [(i, f) for i, a in enumerate(abschnitte) for f in beispielfragen.get(a.quelle, [])]
            self.frage_abschnitt = np.array([i for i, _ in paare])
            # Frage mit Frage vergleichen: bei e5 bekommen dann beide Seiten die Vorsilbe "query: "
            self.frage_vektoren = self._lade_oder_berechne([f"query: {f}" for _, f in paare])

    def _lade_oder_berechne(self, texte: list[str]) -> np.ndarray:
        """Berechnet die Vektoren, aber nur, wenn es diese Texte noch nicht im Cache gibt.

        Der Dateiname enthält einen Fingerabdruck (Hash) der Texte. So bekommt jede Variante
        (mit/ohne Stichwörter, Beispielfragen) ihre eigene Datei, und beim Vergleichen muss
        nichts neu gerechnet werden.
        """
        fingerabdruck = hashlib.sha256("\n\n".join(texte).encode()).hexdigest()[:12]
        cache_datei = self._cache_ordner / f"vektoren_{self._cache_name}_{fingerabdruck}.npz"
        if cache_datei.exists():
            gespeichert = np.load(cache_datei)
            if gespeichert["texte"].tolist() == texte:
                return gespeichert["vektoren"]

        vektoren = self.modell.encode(texte, normalize_embeddings=True, show_progress_bar=True)
        cache_datei.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache_datei, texte=np.array(texte), vektoren=vektoren)
        return vektoren

    def _beste_beispielfrage(self, frage_werte: np.ndarray) -> np.ndarray:
        """Je Abschnitt der Wert seiner ähnlichsten Beispielfrage (ohne Beispielfragen: -∞).

        Die Werte selbst dürfen nicht direkt mit Frage ↔ Text verglichen werden: Frage ähnelt
        Frage schon wegen der Satzform (im Mittel 0,93 gegenüber 0,85 für Frage ↔ Text). Mit
        "der bessere Wert gewinnt" kamen 337 von 340 Top-5-Plätzen über Beispielfragen, der
        Gesetzestext zählte kaum. Deshalb wird nur ihr Platz verwendet (siehe _rrf).
        """
        beste_frage = np.full(len(self.abschnitte), -np.inf)
        np.maximum.at(beste_frage, self.frage_abschnitt, frage_werte)
        return beste_frage

    def suche(self, frage: str, anzahl: int = 5) -> list[Treffer]:
        """Gibt die `anzahl` passendsten Abschnitte zurück, der beste zuerst."""
        original = frage
        if self.umformulierer:
            frage = f"{frage}\n{self.umformulierer(frage)}"
        if self._frage_register:
            frage = erweitere_frage(frage, self._frage_register)
        self.letzte_anfrage = frage
        frage_vektor = self.modell.encode(f"query: {frage}", normalize_embeddings=True)
        aehnlichkeiten = self.vektoren @ frage_vektor
        ranglisten = [aehnlichkeiten]
        self.letzte_naehe = {"text": float(aehnlichkeiten.max())}
        if self.frage_vektoren is not None:
            ranglisten.append(self._beste_beispielfrage(self.frage_vektoren @ frage_vektor))
            self.letzte_naehe["beispielfrage"] = float(ranglisten[-1].max())
        if self.bm25 is not None:
            ranglisten.append(self.bm25.werte(frage))
        if len(ranglisten) > 1:
            aehnlichkeiten = _rrf(ranglisten)
        if self.reranker:
            return self._sortiere_neu(original, np.argsort(-aehnlichkeiten)[:KANDIDATEN])[:anzahl]
        beste = np.argsort(-aehnlichkeiten)[:anzahl]
        return [Treffer(self.abschnitte[i], float(aehnlichkeiten[i])) for i in beste]

    def _sortiere_neu(self, frage: str, kandidaten: np.ndarray) -> list[Treffer]:
        """Der Reranker bewertet jedes Paar (Originalfrage, Abschnitt) und sortiert danach.

        Er bekommt bewusst die Frage ohne Synonyme/Umformulierung und den Abschnitt ohne
        Stichwörter: Er soll selbst verstehen, ob der Gesetzestext die Frage beantwortet.
        """
        texte = [f"{a.quelle} {a.titel}\n{a.text}" for a in (self.abschnitte[i] for i in kandidaten)]
        werte = self.reranker.predict([(frage, t) for t in texte])
        reihenfolge = np.argsort(-werte)
        return [Treffer(self.abschnitte[kandidaten[j]], float(werte[j])) for j in reihenfolge]


if __name__ == "__main__":
    from rag_projekt.loader.gesetz import lade_mietrecht
    from rag_projekt.zerlegen import zerlege

    suche = Suche(zerlege(lade_mietrecht()))
    print("Frage eingeben (leere Zeile beendet):")
    while frage := input("> ").strip():
        for treffer in suche.suche(frage):
            print(f"  {treffer.aehnlichkeit:.3f}  {treffer.abschnitt.quelle}: {treffer.abschnitt.titel}")
