"""Tests für den RAG-Schritt mit falscher Suche und falschem Sprachmodell."""

from rag_projekt.antwort import SYSTEM_PROMPT, baue_nachricht, beantworte
from rag_projekt.dokument import Dokument
from rag_projekt.suche import Treffer

TREFFER = [
    Treffer(Dokument(text="(1) Mangel mindert Miete.", quelle="BGB § 536 Abs. 1", titel="Mietminderung"), 0.9),
    Treffer(Dokument(text="Kaution höchstens drei Monatsmieten.", quelle="BGB § 551", titel="Mietsicherheit"), 0.8),
]


def test_nachricht_enthaelt_quellen_texte_und_frage():
    nachricht = baue_nachricht("Wie hoch ist die Kaution?", TREFFER)
    assert "[BGB § 536 Abs. 1] Mietminderung\n(1) Mangel mindert Miete." in nachricht
    assert "[BGB § 551] Mietsicherheit\nKaution höchstens drei Monatsmieten." in nachricht
    assert nachricht.endswith("Frage: Wie hoch ist die Kaution?")


class _FalscheSuche:
    def suche(self, frage, anzahl):
        self.anzahl = anzahl
        return TREFFER


class _FalschesSprachmodell:
    def antworte(self, system, nachricht):
        self.system, self.nachricht = system, nachricht
        return "Höchstens drei Monatsmieten [BGB § 551]."


def test_beantworte_verbindet_suche_und_sprachmodell():
    suche, sprachmodell = _FalscheSuche(), _FalschesSprachmodell()

    antwort = beantworte("Wie hoch ist die Kaution?", suche, sprachmodell, anzahl=2)

    assert antwort.text == "Höchstens drei Monatsmieten [BGB § 551]."
    assert antwort.treffer == TREFFER
    assert suche.anzahl == 2
    assert sprachmodell.system == SYSTEM_PROMPT
    assert sprachmodell.nachricht == baue_nachricht("Wie hoch ist die Kaution?", TREFFER)


def test_unsichtbare_zeichen_werden_entfernt():
    class _Modell:
        def antworte(self, system, nachricht):
            return "Drei Monatsmieten [\u200bBGB § 551]."

    antwort = beantworte("Kaution?", _FalscheSuche(), _Modell())
    assert antwort.text == "Drei Monatsmieten [BGB § 551]."
