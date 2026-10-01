"""Tests für den RAG-Schritt mit falscher Suche und falschem Sprachmodell."""

from rag_projekt.antwort import NICHTS_GEFUNDEN, STRENGER_PROMPT, SYSTEM_PROMPT, baue_nachricht, beantworte, ist_zitiert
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


# --- ist_zitiert ---------------------------------------------------------------


def test_zitat_mit_absatz_trifft_nur_den_passenden_abschnitt():
    abs_1 = Dokument(text="(1) a.\n(2) b.", quelle="BGB § 556 Abs. 1–2")
    abs_3 = Dokument(text="(3) c.\n(3a) d.", quelle="BGB § 556 Abs. 3–3a")
    # Schreibweise aus einer echten Antwort: schmale Leerzeichen, Gesetz hinten
    antwort = "Die Frist ist ein Jahr [§ 556 Abs. 3a BGB]."
    assert not ist_zitiert(abs_1, antwort)
    assert ist_zitiert(abs_3, antwort)


def test_zitat_ohne_absatz_trifft_alle_abschnitte_des_paragraphen():
    abs_1 = Dokument(text="(1) a.\n(2) b.", quelle="BGB § 556 Abs. 1–2")
    assert ist_zitiert(abs_1, "Ja [**BGB § 556**].")


def test_zitat_mit_absatz_in_klammern_und_nummer():
    mangel = Dokument(text="(1) a.\n(2) b.", quelle="BGB § 536c")
    hauswart = Dokument(text="11. Beleuchtung\n12. Schornstein\n14. Hauswart", quelle="BetrKV § 2 Nr. 11–14")
    assert ist_zitiert(mangel, "Sie müssen es melden [§ 536c (1)].")
    assert ist_zitiert(hauswart, "Ja [BetrKV § 2 Nr. 14].")
    assert not ist_zitiert(hauswart, "Ja [BetrKV § 2 Nr. 8].")


def test_verweis_im_fliesstext_ist_kein_zitat():
    abschnitt = Dokument(text="a.", quelle="BGB § 546a")
    assert not ist_zitiert(abschnitt, "Entschädigung nach § 546a.")


def test_strenger_prompt_ersetzt_nur_die_regel_fuer_nichts_gefunden():
    assert "Rate nicht." in SYSTEM_PROMPT and "Rate nicht." not in STRENGER_PROMPT
    assert NICHTS_GEFUNDEN in STRENGER_PROMPT
    # alles vor und nach der ersetzten Regel bleibt gleich
    anfang, ende = SYSTEM_PROMPT.split("- Wenn die Abschnitte")[0], SYSTEM_PROMPT.split("Rate nicht.")[1]
    assert STRENGER_PROMPT.startswith(anfang) and STRENGER_PROMPT.endswith(ende)


def test_beantworte_mit_anderem_prompt():
    sprachmodell = _FalschesSprachmodell()
    beantworte("Kaution?", _FalscheSuche(), sprachmodell, system_prompt=STRENGER_PROMPT)
    assert sprachmodell.system == STRENGER_PROMPT
