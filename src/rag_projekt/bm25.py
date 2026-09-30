"""Stichwortsuche mit BM25: belohnt Wörter, die in Frage und Abschnitt gemeinsam vorkommen.

Die Vektorsuche vergleicht Bedeutungen und übersieht dabei manchmal ein seltenes, exaktes
Fachwort: Bei "Grundsteuer auf Mieter umlegen – geht das?" stand der Abschnitt, der nur aus
einem Satz mit "Grundsteuer" besteht, auf Platz 100. BM25 zählt dagegen Wörter:

- Ein Wort zählt umso mehr, je seltener es in allen Abschnitten ist (IDF, "inverse document
  frequency"): "Grundsteuer" steht in einem Abschnitt, "Mieter" in fast allen.
- Kommt es in einem Abschnitt mehrfach vor, zählt das mehr, aber mit abnehmendem Zuwachs (K1).
- Lange Abschnitte werden etwas abgewertet, weil sie schon durch ihre Länge mehr Wörter
  enthalten (B).

K1 und B sind die üblichen Standardwerte (Robertson u. a.), bewusst nicht an unseren Fragen
eingestellt. Keine Stoppwortliste ("der", "die" zählen wegen der IDF ohnehin kaum) und keine
Grundformen ("Grundsteuern" ≠ "Grundsteuer").
"""

import re
from collections import Counter

import numpy as np

K1 = 1.5
B = 0.75
WORT = re.compile(r"\w+")  # Buchstaben und Ziffern, also auch "556a"; "§" und Satzzeichen nicht


def woerter(text: str) -> list[str]:
    return WORT.findall(text.lower())


class BM25:
    def __init__(self, texte: list[str]):
        self.haeufigkeiten = [Counter(woerter(t)) for t in texte]
        laengen = np.array([sum(h.values()) for h in self.haeufigkeiten], dtype=float)
        # Nenner-Anteil, der nur vom Abschnitt abhängt, einmal vorab berechnet
        self.normierung = K1 * (1 - B + B * laengen / laengen.mean())
        anzahl = len(texte)
        in_abschnitten = Counter(w for h in self.haeufigkeiten for w in h)
        # "+ 1" im Logarithmus hält die IDF positiv, auch für Wörter in mehr als der Hälfte
        self.idf = {w: np.log((anzahl - n + 0.5) / (n + 0.5) + 1) for w, n in in_abschnitten.items()}

    def werte(self, frage: str) -> np.ndarray:
        """BM25-Wert jedes Abschnitts für die Frage; 0, wenn kein Wort übereinstimmt."""
        ergebnis = np.zeros(len(self.haeufigkeiten))
        for wort in set(woerter(frage)):
            if wort not in self.idf:
                continue
            anzahl = np.array([h[wort] for h in self.haeufigkeiten], dtype=float)
            ergebnis += self.idf[wort] * anzahl * (K1 + 1) / (anzahl + self.normierung)
        return ergebnis
