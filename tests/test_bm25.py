"""Tests für die Stichwortsuche BM25."""

import numpy as np

from rag_projekt.bm25 import BM25, woerter


def test_woerter_klein_und_ohne_satzzeichen():
    assert woerter("Grundsteuer, § 556a BGB!") == ["grundsteuer", "556a", "bgb"]


def test_seltenes_wort_zaehlt_mehr_als_haeufiges():
    bm25 = BM25(["miete miete grundsteuer", "miete wasser", "miete strom"])
    # "miete" steht überall, "grundsteuer" nur im ersten Abschnitt
    assert bm25.idf["grundsteuer"] > bm25.idf["miete"]
    werte = bm25.werte("Grundsteuer")
    assert werte[0] > 0 and werte[1] == werte[2] == 0


def test_ohne_gemeinsame_woerter_alles_null():
    assert np.all(BM25(["miete", "kaution"]).werte("Parkett") == 0)


def test_wiederholung_bringt_abnehmenden_zuwachs():
    bm25 = BM25(["kaution a a a", "kaution kaution a a", "kaution kaution kaution kaution", "b b b b"])
    einmal, zweimal, viermal, _ = bm25.werte("kaution")
    assert einmal < zweimal < viermal
    assert zweimal - einmal > viermal - zweimal
