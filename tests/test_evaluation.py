"""Tests für die Auswertung."""

import pytest

from rag_projekt.dokument import Dokument
from rag_projekt.evaluation import (
    Frage,
    kennzahlen,
    lade_fragen,
    messe_suche,
    paragraphen_in,
    rang,
)
from rag_projekt.suche import Treffer


def _frage(paragraphen, typ="alltag", id=1):
    return Frage(id=id, typ=typ, frage="?", paragraphen=paragraphen, kernaussage="")


def test_paragraphen_in_erkennt_verschiedene_schreibweisen():
    text = "Siehe [BGB § 558 Abs. 1–2], [§ 536c Abs. 1] und §573a."
    assert paragraphen_in(text) == ["§ 558", "§ 536c", "§ 573a"]


def test_rang_findet_ersten_richtigen_abschnitt():
    quellen = ["BGB § 536c", "BGB § 536", "BGB § 536 Abs. 2"]
    assert rang(_frage(["§ 536"]), quellen) == 2


def test_rang_verwechselt_536_nicht_mit_536c():
    assert rang(_frage(["§ 536"]), ["BGB § 536c", "BGB § 536d"]) is None


def test_rang_akzeptiert_jeden_erwarteten_paragraphen():
    assert rang(_frage(["§ 540", "§ 553"]), ["BGB § 1", "BGB § 553"]) == 2


def test_kennzahlen():
    werte = kennzahlen([1, 2, 4, None])
    assert werte["treffer@1"] == 0.25
    assert werte["treffer@3"] == 0.5
    assert werte["treffer@5"] == 0.75
    assert werte["mrr"] == pytest.approx((1 + 1 / 2 + 1 / 4) / 4)


def test_messe_suche_ueberspringt_fragen_ausserhalb_des_gesetzes():
    class _Suche:
        def suche(self, frage, anzahl):
            return [Treffer(Dokument(text="", quelle="BGB § 551"), 0.9)]

    fragen = [_frage(["§ 551"], id=1), _frage(["§ 551"], typ="fachlich", id=2), _frage([], typ="ausserhalb", id=3)]
    ergebnis = messe_suche(_Suche(), fragen)

    assert [e["id"] for e in ergebnis["fragen"]] == [1, 2]
    assert ergebnis["kennzahlen"]["alle"]["treffer@1"] == 1.0


def test_fragenkatalog_ist_gueltig():
    fragen = lade_fragen()
    assert len({f.id for f in fragen}) == len(fragen)
    for f in fragen:
        assert f.typ in ("alltag", "fachlich", "ausserhalb")
        assert (f.paragraphen == []) == (f.typ == "ausserhalb")
        assert all(paragraphen_in(p) == [p] for p in f.paragraphen)
