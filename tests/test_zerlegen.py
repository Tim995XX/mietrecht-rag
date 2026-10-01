"""Tests für das Zerlegen von Dokumenten in Abschnitte."""

from rag_projekt.dokument import Dokument
from rag_projekt.zerlegen import zerlege, zerlege_dokument


def _dokument(text: str) -> Dokument:
    return Dokument(text=text, quelle="BGB § 1", titel="Test")


def test_kurzes_dokument_bleibt_ganz():
    dokument = _dokument("(1) eins zwei.\n(2) drei vier.")
    assert zerlege_dokument(dokument, max_woerter=10) == [dokument]


def test_langes_dokument_wird_an_absaetzen_geteilt_und_gruppiert():
    # Je 3 Wörter pro Absatz, Grenze 6: (1)+(2) passen zusammen, (3) nicht mehr.
    dokument = _dokument("(1) a b.\n(2) c d.\n(3) e f.")
    abschnitte = zerlege_dokument(dokument, max_woerter=6)

    assert [a.text for a in abschnitte] == ["(1) a b.\n(2) c d.", "(3) e f."]
    assert [a.quelle for a in abschnitte] == ["BGB § 1 Abs. 1–2", "BGB § 1 Abs. 3"]
    assert all(a.titel == "Test" for a in abschnitte)


def test_aufzaehlung_bleibt_beim_absatz():
    dokument = _dokument("(1) Gilt für\n1. Keller,\n2. Garagen.\n(2) Sonst nicht.")
    abschnitte = zerlege_dokument(dokument, max_woerter=5)

    assert [a.text for a in abschnitte] == [
        "(1) Gilt für\n1. Keller,\n2. Garagen.",
        "(2) Sonst nicht.",
    ]


def test_absatz_mit_buchstabe():
    dokument = _dokument("(1) a b.\n(1a) c d.")
    abschnitte = zerlege_dokument(dokument, max_woerter=4)
    assert [a.quelle for a in abschnitte] == ["BGB § 1 Abs. 1", "BGB § 1 Abs. 1a"]


def test_zu_langer_text_ohne_absaetze_bleibt_ganz():
    dokument = _dokument("ein langer Text ohne Absatznummern")
    assert zerlege_dokument(dokument, max_woerter=2) == [dokument]


def test_ohne_absaetze_wird_jede_nummer_ein_abschnitt():
    # Wie BetrKV § 2: Einleitungssatz, dann eine Aufzählung ohne Absätze. Die Nummern werden
    # nicht gruppiert, auch wenn mehrere zusammen unter die Grenze passen würden.
    dokument = _dokument("Kosten sind:\n1. a b.\n2. c d.\n3. e f.")
    abschnitte = zerlege_dokument(dokument, max_woerter=8)

    assert [a.text for a in abschnitte] == ["Kosten sind:\n1. a b.", "2. c d.", "3. e f."]
    assert [a.quelle for a in abschnitte] == ["BGB § 1 Nr. 1", "BGB § 1 Nr. 2", "BGB § 1 Nr. 3"]


def test_schlusssatz_ohne_nummer_bleibt_bei_der_letzten_nummer():
    dokument = _dokument("1. a b.\n2. c d.\nGilt nicht für alte Anlagen.")
    abschnitte = zerlege_dokument(dokument, max_woerter=5)
    assert [a.text for a in abschnitte] == ["1. a b.", "2. c d.\nGilt nicht für alte Anlagen."]


def test_absaetze_haben_vorrang_vor_nummern():
    dokument = _dokument("(1) Gilt für\n1. a,\n2. b.\n(2) c d.")
    abschnitte = zerlege_dokument(dokument, max_woerter=5)
    assert [a.quelle for a in abschnitte] == ["BGB § 1 Abs. 1", "BGB § 1 Abs. 2"]


def test_zerlege_behaelt_reihenfolge():
    kurz = _dokument("kurz.")
    lang = Dokument(text="(1) a b.\n(2) c d.", quelle="BGB § 2")
    assert [a.quelle for a in zerlege([kurz, lang], max_woerter=3)] == [
        "BGB § 1",
        "BGB § 2 Abs. 1",
        "BGB § 2 Abs. 2",
    ]


def test_abschnitte_behalten_gliederung():
    lang = Dokument(text="(1) " + "a " * 150 + "\n(2) " + "b " * 150, quelle="BGB § 2", gliederung="Wohnraum")
    abschnitte = zerlege_dokument(lang)
    assert len(abschnitte) == 2
    assert [a.gliederung for a in abschnitte] == ["Wohnraum", "Wohnraum"]
