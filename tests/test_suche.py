"""Tests für die Suche.

Statt des echten Embedding-Modells (1 GB, langsam) benutzen wir ein falsches
Modell, das nur zählt, welche Stichwörter in einem Text vorkommen. Damit lässt
sich die Logik drumherum schnell und vorhersagbar prüfen.
"""

import numpy as np
import pytest

from rag_projekt import suche as suche_modul
from rag_projekt.dokument import Dokument
from rag_projekt.suche import Suche

STICHWOERTER = ["miete", "kaution", "kündigung"]


class _FalschesModell:
    def __init__(self, modell_name, device):
        self.aufrufe = 0

    def encode(self, texte, normalize_embeddings, show_progress_bar=False):
        self.aufrufe += 1
        einzeln = isinstance(texte, str)
        liste = [texte] if einzeln else texte
        vektoren = np.array(
            [[t.lower().count(w) for w in STICHWOERTER] for t in liste], dtype=float
        )
        vektoren /= np.linalg.norm(vektoren, axis=1, keepdims=True)
        return vektoren[0] if einzeln else vektoren


ABSCHNITTE = [
    Dokument(text="Die Miete ist monatlich zu zahlen.", quelle="BGB § 1", titel="Miete"),
    Dokument(text="Die Kaution beträgt drei Monatsmieten.", quelle="BGB § 2", titel="Kaution"),
    Dokument(text="Die Kündigung bedarf der Schriftform.", quelle="BGB § 3", titel="Kündigung"),
]


@pytest.fixture(autouse=True)
def falsches_modell(monkeypatch):
    monkeypatch.setattr(suche_modul, "SentenceTransformer", _FalschesModell)


def test_bester_treffer_zuerst(tmp_path):
    ergebnis = Suche(ABSCHNITTE, cache_ordner=tmp_path).suche("Wie funktioniert die Kündigung?")
    assert ergebnis[0].abschnitt.quelle == "BGB § 3"
    assert ergebnis[0].aehnlichkeit == pytest.approx(1.0)


def test_anzahl_begrenzt_treffer(tmp_path):
    assert len(Suche(ABSCHNITTE, cache_ordner=tmp_path).suche("Miete", anzahl=2)) == 2


def test_vektoren_werden_zwischengespeichert(tmp_path):
    Suche(ABSCHNITTE, cache_ordner=tmp_path)
    zweite = Suche(ABSCHNITTE, cache_ordner=tmp_path)
    assert zweite.modell.aufrufe == 0  # alles aus dem Cache geladen


def test_geaenderte_abschnitte_werden_neu_berechnet(tmp_path):
    Suche(ABSCHNITTE, cache_ordner=tmp_path)
    zweite = Suche(ABSCHNITTE[:2], cache_ordner=tmp_path)
    assert zweite.modell.aufrufe == 1
    assert len(zweite.vektoren) == 2
