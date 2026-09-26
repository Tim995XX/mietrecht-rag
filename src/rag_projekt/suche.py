"""Semantische Suche: findet zu einer Frage die inhaltlich passendsten Abschnitte.

Ein Embedding-Modell wandelt jeden Text in einen Vektor (eine Liste von Zahlen) um.
Texte mit ähnlicher Bedeutung bekommen ähnliche Vektoren. Die Ähnlichkeit messen wir
mit der Kosinus-Ähnlichkeit; weil alle Vektoren auf Länge 1 normiert sind, ist das
einfach das Skalarprodukt.

Für ein paar hundert Abschnitte reicht dafür NumPy. Eine Vektordatenbank
(z. B. Chroma oder FAISS) lohnt sich erst bei sehr vielen Abschnitten.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from rag_projekt.dokument import Dokument
from rag_projekt.register import Eintrag, erweitere_frage, lade_register, stichwoerter

MODELL = "intfloat/multilingual-e5-base"
SYNONYM_MODI = ("frage", "abschnitte", "beide")  # siehe register.py
DATEN_ORDNER = Path(__file__).resolve().parents[2] / "daten"


@dataclass
class Treffer:
    abschnitt: Dokument
    aehnlichkeit: float  # zwischen -1 und 1, höher = passender


def _passage_text(abschnitt: Dokument, register: list[Eintrag] | None = None) -> str:
    """Der Text, der eingebettet wird. e5-Modelle erwarten die Vorsilbe "passage: "."""
    text = f"passage: {abschnitt.quelle} {abschnitt.titel}\n{abschnitt.text}"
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
    ):
        if synonyme not in (None, *SYNONYM_MODI):
            raise ValueError(f"Unbekannter Synonym-Modus: {synonyme}")
        if synonyme and register is None:
            register = lade_register()
        self.abschnitte = abschnitte
        self.modell = SentenceTransformer(modell_name, device="cpu")
        self._frage_register = register if synonyme in ("frage", "beide") else None
        abschnitt_register = register if synonyme in ("abschnitte", "beide") else None
        # Eigene Cache-Datei je Variante, damit beim Vergleichen nicht jedes Mal neu gerechnet wird
        endung = "_stichwoerter" if abschnitt_register else ""
        cache_datei = cache_ordner / f"vektoren_{modell_name.replace('/', '_')}{endung}.npz"
        texte = [_passage_text(a, abschnitt_register) for a in abschnitte]
        self.vektoren = self._lade_oder_berechne(texte, cache_datei)

    def _lade_oder_berechne(self, texte: list[str], cache_datei: Path) -> np.ndarray:
        """Berechnet die Vektoren aller Abschnitte, aber nur, wenn sich die Texte geändert haben."""
        if cache_datei.exists():
            gespeichert = np.load(cache_datei)
            if gespeichert["texte"].tolist() == texte:
                return gespeichert["vektoren"]

        vektoren = self.modell.encode(texte, normalize_embeddings=True, show_progress_bar=True)
        cache_datei.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache_datei, texte=np.array(texte), vektoren=vektoren)
        return vektoren

    def suche(self, frage: str, anzahl: int = 5) -> list[Treffer]:
        """Gibt die `anzahl` passendsten Abschnitte zurück, der beste zuerst."""
        if self._frage_register:
            frage = erweitere_frage(frage, self._frage_register)
        frage_vektor = self.modell.encode(f"query: {frage}", normalize_embeddings=True)
        aehnlichkeiten = self.vektoren @ frage_vektor
        beste = np.argsort(-aehnlichkeiten)[:anzahl]
        return [Treffer(self.abschnitte[i], float(aehnlichkeiten[i])) for i in beste]


if __name__ == "__main__":
    from rag_projekt.loader.gesetz import lade_mietrecht
    from rag_projekt.zerlegen import zerlege

    suche = Suche(zerlege(lade_mietrecht()))
    print("Frage eingeben (leere Zeile beendet):")
    while frage := input("> ").strip():
        for treffer in suche.suche(frage):
            print(f"  {treffer.aehnlichkeit:.3f}  {treffer.abschnitt.quelle}: {treffer.abschnitt.titel}")
