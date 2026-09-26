"""Tests für Umformulieren und Beispielfragen, mit einem falschen Sprachmodell."""

import json

from rag_projekt.anreicherung import erzeuge_beispielfragen, lies_fragen, umformuliere
from rag_projekt.dokument import Dokument


class _FalschesModell:
    def __init__(self, antwort):
        self.antwort = antwort
        self.aufrufe = 0

    def antworte(self, system, nachricht):
        self.aufrufe += 1
        return self.antwort


def test_umformulieren():
    assert umformuliere("Kaution?", _FalschesModell("  Mietsicherheit \n")) == "Mietsicherheit"


def test_fragen_lesen_trotz_nummern_und_strichen():
    text = "1. Muss ich zahlen?\n- Darf der das?\n\nHier noch ein Satz.\n• Wie lange?"
    assert lies_fragen(text) == ["Muss ich zahlen?", "Darf der das?", "Wie lange?"]


def test_beispielfragen_werden_gespeichert_und_fortgesetzt(tmp_path):
    datei = tmp_path / "fragen.json"
    abschnitte = [Dokument("Text 1", "BGB § 1", "A"), Dokument("Text 2", "BGB § 2", "B")]
    datei.write_text(json.dumps({"BGB § 1": ["Alt?"]}), encoding="utf-8")

    modell = _FalschesModell("Neu?")
    fragen = erzeuge_beispielfragen(abschnitte, modell, datei)

    assert modell.aufrufe == 1  # § 1 war schon da
    assert fragen == {"BGB § 1": ["Alt?"], "BGB § 2": ["Neu?"]}
    assert json.loads(datei.read_text(encoding="utf-8")) == fragen


def test_umformulierer_speichert_je_lauf(tmp_path):
    from rag_projekt.anreicherung import Umformulierer

    modell = _FalschesModell("Mietsicherheit")
    umformulierer = Umformulierer(modell, tmp_path)
    umformulierer("Kaution?")
    umformulierer("Kaution?")
    assert modell.aufrufe == 1  # zweites Mal aus dem Speicher
    umformulierer.lauf = 2
    umformulierer("Kaution?")
    assert modell.aufrufe == 2  # neuer Lauf, neue Umformulierung
