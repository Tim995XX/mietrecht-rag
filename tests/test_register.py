"""Tests für die Synonymliste."""

from rag_projekt.dokument import Dokument
from rag_projekt.register import Eintrag, erweitere_frage, lade_register, stichwoerter

REGISTER = [
    Eintrag(alltag=["Kaution"], gesetz="Mietsicherheit", paragraphen=["§ 551", "§ 566a"]),
    Eintrag(alltag=["Nebenkosten", "Heizkosten"], gesetz="Betriebskosten", paragraphen=["§ 556"]),
    Eintrag(alltag=["Tod"], gesetz="Tod des Mieters", paragraphen=["§ 563"]),
]


def test_frage_bekommt_gesetzesbegriff():
    assert erweitere_frage("Wie hoch darf die Kaution sein?", REGISTER) == (
        "Wie hoch darf die Kaution sein? (Mietsicherheit)"
    )


def test_wortformen_und_grossschreibung():
    assert "Mietsicherheit" in erweitere_frage("kautionskonto gesperrt", REGISTER)


def test_nur_am_wortanfang():
    # "Tod" steckt in "Methode", darf dort aber nicht passen
    assert erweitere_frage("Welche Methode ist erlaubt?", REGISTER) == "Welche Methode ist erlaubt?"


def test_mehrere_eintraege():
    erweitert = erweitere_frage("Kaution und Nebenkosten", REGISTER)
    assert erweitert.endswith("(Mietsicherheit; Betriebskosten)")


def test_stichwoerter_nach_paragraph():
    abschnitt = Dokument(text="...", quelle="BGB § 556 Abs. 1–2", titel="Betriebskosten")
    assert stichwoerter(abschnitt, REGISTER) == ["Nebenkosten", "Heizkosten"]


def test_kein_verwechseln_von_556_und_556a():
    abschnitt = Dokument(text="...", quelle="BGB § 556a", titel="Abrechnungsmaßstab")
    assert stichwoerter(abschnitt, REGISTER) == []


def test_echte_liste_ist_gueltig():
    register = lade_register()
    assert len(register) > 20
    for eintrag in register:
        assert eintrag.alltag and eintrag.gesetz
        assert all(p.startswith("§ ") for p in eintrag.paragraphen)
