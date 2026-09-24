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

MODELL = "intfloat/multilingual-e5-base"
DATEN_ORDNER = Path(__file__).resolve().parents[2] / "daten"


@dataclass
class Treffer:
    abschnitt: Dokument
    aehnlichkeit: float  # zwischen -1 und 1, höher = passender


def _passage_text(abschnitt: Dokument) -> str:
    """Der Text, der eingebettet wird. e5-Modelle erwarten die Vorsilbe "passage: "."""
    return f"passage: {abschnitt.quelle} {abschnitt.titel}\n{abschnitt.text}"


class Suche:
    def __init__(
        self,
        abschnitte: list[Dokument],
        modell_name: str = MODELL,
        cache_ordner: Path = DATEN_ORDNER,
    ):
        self.abschnitte = abschnitte
        self.modell = SentenceTransformer(modell_name, device="cpu")
        cache_datei = cache_ordner / f"vektoren_{modell_name.replace('/', '_')}.npz"
        self.vektoren = self._lade_oder_berechne(cache_datei)

    def _lade_oder_berechne(self, cache_datei: Path) -> np.ndarray:
        """Berechnet die Vektoren aller Abschnitte, aber nur, wenn sich die Texte geändert haben."""
        texte = [_passage_text(a) for a in self.abschnitte]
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
