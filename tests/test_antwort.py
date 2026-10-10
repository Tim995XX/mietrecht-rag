"""Tests für den RAG-Schritt mit falscher Suche und falschem Sprachmodell."""

from rag_projekt.antwort import (
    NICHTS_GEFUNDEN,
    SELBSTPRUEFUNG,
    STRENGER_PROMPT,
    SYSTEM_PROMPT,
    baue_nachricht,
    beantworte,
    ist_zitiert,
)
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


def test_ergaenze_paragraphen_gibt_alle_teile_in_gesetzesreihenfolge():
    from rag_projekt.antwort import ergaenze_paragraphen

    abschnitte = [Dokument(text=t, quelle=q) for q, t in [
        ("BGB § 559 Abs. 1–3", "(1) 8 Prozent"), ("BGB § 559 Abs. 3a", "(3a) 3 Euro"),
        ("BGB § 559 Abs. 4–6", "(4) Härte"), ("BGB § 551", "Kaution"),
        ("BetrKV § 2 Nr. 1", "Grundsteuer"), ("BetrKV § 2 Nr. 2", "Wasser"),
    ]]
    nach_quelle = {a.quelle: a for a in abschnitte}
    treffer = [Treffer(nach_quelle[q], w) for q, w in [
        ("BGB § 559 Abs. 3a", 0.9), ("BGB § 551", 0.8), ("BGB § 559 Abs. 4–6", 0.7), ("BetrKV § 2 Nr. 1", 0.6),
    ]]

    ergebnis = ergaenze_paragraphen(treffer, abschnitte)

    # § 559 vollständig an der Stelle des ersten Teils; der spätere Teil (Abs. 4–6) fällt dort weg;
    # BetrKV § 2 ist nach Nummern geteilt und bleibt einzeln
    assert [t.abschnitt.quelle for t in ergebnis] == [
        "BGB § 559 Abs. 1–3", "BGB § 559 Abs. 3a", "BGB § 559 Abs. 4–6", "BGB § 551", "BetrKV § 2 Nr. 1",
    ]
    assert [t.aehnlichkeit for t in ergebnis[:3]] == [0.9, 0.9, 0.9]


def test_selbstpruefung_schickt_entwurf_und_gibt_pruefung_aus():
    class _Modell:
        def __init__(self):
            self.anfragen = []

        def antworte(self, system, nachricht):
            self.anfragen.append((system, nachricht))
            return "Entwurf [BGB § 551]." if len(self.anfragen) == 1 else "Geprüft [​BGB § 551]."

    sprachmodell = _Modell()
    antwort = beantworte("Kaution?", _FalscheSuche(), sprachmodell, selbstpruefung=True)

    assert antwort.text == "Geprüft [BGB § 551]."
    assert antwort.entwurf == "Entwurf [BGB § 551]."
    (system_1, nachricht_1), (system_2, nachricht_2) = sprachmodell.anfragen
    assert system_1 == SYSTEM_PROMPT and system_2 == SYSTEM_PROMPT + SELBSTPRUEFUNG
    assert nachricht_2 == nachricht_1 + "\n\nEntwurf:\nEntwurf [BGB § 551]."


def test_ohne_selbstpruefung_nur_eine_anfrage_und_kein_entwurf():
    antwort = beantworte("Kaution?", _FalscheSuche(), _FalschesSprachmodell())
    assert antwort.entwurf is None
