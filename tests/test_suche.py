"""Tests für die Suche.

Statt des echten Embedding-Modells (1 GB, langsam) benutzen wir ein falsches
Modell, das nur zählt, welche Stichwörter in einem Text vorkommen. Damit lässt
sich die Logik drumherum schnell und vorhersagbar prüfen.
"""

import numpy as np
import pytest

from rag_projekt import suche as suche_modul
from rag_projekt.dokument import Dokument
from rag_projekt.suche import Suche, _passage_text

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


def test_synonyme_frage_erweitern(tmp_path):
    from rag_projekt.register import Eintrag

    register = [Eintrag(alltag=["Sicherheit"], gesetz="Kaution", paragraphen=["§ 2"])]
    suche = Suche(ABSCHNITTE, cache_ordner=tmp_path, synonyme="frage", register=register)
    # Ohne Synonym enthält die Frage keines der Stichwörter des falschen Modells
    assert suche.suche("Sicherheit zahlen?")[0].abschnitt.quelle == "BGB § 2"


def test_synonyme_abschnitte_ergaenzen(tmp_path):
    from rag_projekt.register import Eintrag

    register = [Eintrag(alltag=["Miete"], gesetz="-", paragraphen=["§ 3"])]
    suche = Suche(ABSCHNITTE, cache_ordner=tmp_path, synonyme="abschnitte", register=register)
    # § 3 enthält jetzt "Kündigung" und "Miete" (Stichwort) und liegt damit näher an der Frage
    ergebnis = suche.suche("Kündigung der Miete")
    assert ergebnis[0].abschnitt.quelle == "BGB § 3"
    assert len(list(tmp_path.glob("vektoren_*.npz"))) == 1  # eigene Datei nur für diese Variante


def test_unbekannter_synonym_modus(tmp_path):
    with pytest.raises(ValueError):
        Suche(ABSCHNITTE, cache_ordner=tmp_path, synonyme="quatsch")


def test_umformulierer_ergaenzt_frage(tmp_path):
    suche = Suche(ABSCHNITTE, cache_ordner=tmp_path, umformulierer=lambda frage: "Kaution")
    assert suche.suche("Sicherheit zahlen?")[0].abschnitt.quelle == "BGB § 2"
    assert suche.letzte_anfrage == "Sicherheit zahlen?\nKaution"


def test_beispielfrage_zaehlt_fuer_ihren_abschnitt(tmp_path):
    # Die Beispielfrage zu § 1 enthält "Kündigung", der Text von § 1 nicht
    fragen = {"BGB § 1": ["Kündigung wegen Miete?"], "BGB § 2": ["Kaution?"], "BGB § 3": ["Kündigung?"]}
    suche = Suche(ABSCHNITTE, cache_ordner=tmp_path, beispielfragen=fragen)
    ergebnis = suche.suche("Kündigung", anzahl=3)
    assert ergebnis[0].abschnitt.quelle == "BGB § 3"  # Text und Beispielfrage auf Platz 1
    assert ergebnis[1].abschnitt.quelle == "BGB § 1"  # Text gleichauf mit § 2, Beispielfrage besser
    assert len(ergebnis) == 3  # jeder Abschnitt nur einmal


def test_varianten_bekommen_eigene_cache_dateien(tmp_path):
    Suche(ABSCHNITTE, cache_ordner=tmp_path)
    Suche(ABSCHNITTE, cache_ordner=tmp_path, beispielfragen={"BGB § 1": ["Miete?"]})
    assert len(list(tmp_path.glob("vektoren_*.npz"))) == 2


def test_plaetze_bei_gleichstand():
    werte = np.array([0.9, 0.5, 0.5, 0.1])
    assert suche_modul._plaetze(werte).tolist() == [1, 2, 2, 4]



class _FalscherReranker:
    """Bewertet ein Paar danach, ob das Wort "Kaution" im Abschnitt steht."""

    def __init__(self, modell_name, device):
        self.paare = []

    def predict(self, paare):
        self.paare = paare
        return np.array([float("Kaution" in text) for _, text in paare])


def test_reranker_sortiert_neu(tmp_path, monkeypatch):
    monkeypatch.setattr(suche_modul, "CrossEncoder", _FalscherReranker)
    suche = Suche(ABSCHNITTE, cache_ordner=tmp_path, reranker="falsch")
    ergebnis = suche.suche("Kündigung", anzahl=2)
    # Die Vektorsuche hätte § 3 vorn, der Reranker zieht § 2 nach oben
    assert ergebnis[0].abschnitt.quelle == "BGB § 2"
    assert len(ergebnis) == 2
    assert len(suche.reranker.paare) == 3  # alle Kandidaten bewertet, nicht nur die ersten 2


def test_reranker_bekommt_originalfrage(tmp_path, monkeypatch):
    from rag_projekt.register import Eintrag

    monkeypatch.setattr(suche_modul, "CrossEncoder", _FalscherReranker)
    register = [Eintrag(alltag=["Sicherheit"], gesetz="Kaution", paragraphen=["§ 2"])]
    suche = Suche(ABSCHNITTE, cache_ordner=tmp_path, synonyme="frage", register=register, reranker="falsch")
    suche.suche("Sicherheit zahlen?")
    assert {frage for frage, _ in suche.reranker.paare} == {"Sicherheit zahlen?"}


def test_stichwortsuche_findet_seltenes_wort(tmp_path):
    # Das falsche Modell kennt "Grundsteuer" nicht (Vektor nur aus miete/kaution/kündigung),
    # die Vektorsuche allein setzt den Grundsteuer-Abschnitt deshalb nicht nach vorn.
    abschnitte = ABSCHNITTE + [Dokument(text="Die Grundsteuer ist umlagefähig, Miete.", quelle="BetrKV § 2 Nr. 1")]
    frage = "Grundsteuer auf die Miete umlegen?"
    ohne = Suche(abschnitte, cache_ordner=tmp_path).suche(frage, anzahl=1)
    mit = Suche(abschnitte, cache_ordner=tmp_path, stichwortsuche=True).suche(frage, anzahl=1)
    assert ohne[0].abschnitt.quelle == "BGB § 1"
    assert mit[0].abschnitt.quelle == "BetrKV § 2 Nr. 1"


def test_gliederung_nur_mit_schalter_im_eingebetteten_text():
    abschnitt = Dokument(text="Text.", quelle="BGB § 573c", titel="Fristen", gliederung="Wohnraum › Beendigung")
    assert _passage_text(abschnitt) == "passage: BGB § 573c Fristen\nText."
    assert _passage_text(abschnitt, gliederung=True) == "passage: BGB § 573c Fristen\nWohnraum › Beendigung\nText."
