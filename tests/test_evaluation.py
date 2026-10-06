"""Tests für die Auswertung."""

import json

import pytest
import requests

from rag_projekt.antwort import Antwort
from rag_projekt.dokument import Dokument
from rag_projekt.evaluation import (
    EVALUATION_ORDNER,
    Frage,
    bewerte_antwort,
    kennzahlen,
    kennzahlen_antworten,
    lade_fragen,
    lies_json,
    messe_antworten,
    messe_suche,
    nummern_in,
    paragraphen_in,
    pruefe,
    rang,
    zitierte_paragraphen,
)
from rag_projekt.suche import Treffer


def _frage(paragraphen, typ="alltag", id=1):
    return Frage(id=id, typ=typ, frage="?", paragraphen=paragraphen, kernaussage="")


def test_paragraphen_in_erkennt_verschiedene_schreibweisen():
    text = "Siehe [BGB § 558 Abs. 1–2], [§ 536c Abs. 1] und §573a."
    assert paragraphen_in(text) == ["§ 558", "§ 536c", "§ 573a"]


def test_nur_zitate_in_eckigen_klammern_zaehlen():
    antwort = "Entschädigung nach § 546a [BGB § 571 Abs. 1]; siehe § 721 ZPO [§\u202f569 Abs. 3, § 543]."
    assert zitierte_paragraphen(antwort) == {"§ 571", "§ 569", "§ 543"}


def test_rang_findet_ersten_richtigen_abschnitt():
    quellen = ["BGB § 536c", "BGB § 536", "BGB § 536 Abs. 2"]
    assert rang(_frage(["§ 536"]), quellen) == 2


def test_rang_verwechselt_536_nicht_mit_536c():
    assert rang(_frage(["§ 536"]), ["BGB § 536c", "BGB § 536d"]) is None


def test_rang_akzeptiert_jeden_erwarteten_paragraphen():
    assert rang(_frage(["§ 540", "§ 553"]), ["BGB § 1", "BGB § 553"]) == 2


def test_nummern_in():
    assert nummern_in("BetrKV § 2 Nr. 11–14") == {11, 12, 13, 14}
    assert nummern_in("BetrKV § 2 Nr. 17") == {17}
    assert nummern_in("BGB § 556 Abs. 3–3a") is None


def test_rang_prueft_nummern_der_betrkv():
    hauswart = Frage(id=1, typ="alltag", frage="?", paragraphen=["§ 2"], kernaussage="", nummern=[14])
    quellen = ["BetrKV § 2 Nr. 4", "BetrKV § 1", "BetrKV § 2 Nr. 11–14"]
    assert rang(hauswart, quellen) == 3
    # Ohne Nummern zählt wie bisher jeder Abschnitt des Paragraphen
    ohne = Frage(id=2, typ="alltag", frage="?", paragraphen=["§ 2"], kernaussage="")
    assert rang(ohne, quellen) == 1


def test_kennzahlen():
    werte = kennzahlen([1, 2, 4, None])
    assert werte["treffer@1"] == 0.25
    assert werte["treffer@3"] == 0.5
    assert werte["treffer@5"] == 0.75
    assert werte["mrr"] == pytest.approx((1 + 1 / 2 + 1 / 4) / 4)


def test_messe_suche_ueberspringt_fragen_ausserhalb_des_gesetzes():
    class _Suche:
        letzte_anfrage = ""

        def suche(self, frage, anzahl):
            return [Treffer(Dokument(text="", quelle="BGB § 551"), 0.9)]

    fragen = [_frage(["§ 551"], id=1), _frage(["§ 551"], typ="fachlich", id=2), _frage([], typ="ausserhalb", id=3)]
    ergebnis = messe_suche(_Suche(), fragen)

    assert [e["id"] for e in ergebnis["fragen"]] == [1, 2]
    assert ergebnis["kennzahlen"]["alle"]["treffer@1"] == 1.0


@pytest.mark.parametrize("datei", ["fragen.json", "holdout.json", "nebenkosten.json", "nebenkosten_2.json"])
def test_fragenkatalog_ist_gueltig(datei):
    fragen = lade_fragen(EVALUATION_ORDNER / datei)
    assert len({f.id for f in fragen}) == len(fragen)
    for f in fragen:
        assert f.typ in ("alltag", "fachlich", "ausserhalb")
        assert (f.paragraphen == []) == (f.typ == "ausserhalb")
        assert all(paragraphen_in(p) == [p] for p in f.paragraphen)
        # Nummern gibt es nur bei BetrKV § 2 (im BGB-Mietrecht kommt kein § 2 vor)
        assert not f.nummern or "§ 2" in f.paragraphen


# --- Antworten ---------------------------------------------------------------

TREFFER = [Treffer(Dokument(text="Höchstens drei Monatsmieten.", quelle="BGB § 551"), 0.9)]


class _Modell:
    """Gibt immer denselben Text zurück, egal was gefragt wird."""

    def __init__(self, text):
        self.text = text

    def antworte(self, system, nachricht):
        self.nachricht = nachricht
        return self.text


def test_lies_json_auch_mit_text_drumherum():
    assert lies_json('Hier mein Urteil: {"korrekt": true} Ende.') == {"korrekt": True}
    assert lies_json("kein JSON") == {}


def test_pruefe_gibt_frage_kernaussage_abschnitte_und_antwort_weiter():
    pruefer = _Modell('{"korrekt": true, "belegt": false, "begruendung": "Satz 2 fehlt."}')
    frage = Frage(id=1, typ="alltag", frage="Kaution?", paragraphen=["§ 551"], kernaussage="Drei Monatsmieten.")

    urteil = pruefe(pruefer, frage, Antwort("Drei Monatsmieten [BGB § 551].", TREFFER))

    assert urteil == {"korrekt": True, "belegt": False, "begruendung": "Satz 2 fehlt."}
    for teil in ("Kaution?", "Drei Monatsmieten.", "[BGB § 551]", "Höchstens drei Monatsmieten."):
        assert teil in pruefer.nachricht


def test_pruefe_ungueltiges_urteil_wird_zu_none():
    urteil = pruefe(_Modell('{"korrekt": "vielleicht"}'), _frage(["§ 551"]), Antwort("", TREFFER))
    assert urteil["korrekt"] is None and urteil["belegt"] is None


def test_einzelaussagen_belegt_nur_wenn_alle_aussagen_belegt():
    pruefer = _Modell(json.dumps({"korrekt": True, "belegt": True, "aussagen": [
        {"aussage": "Höchstens drei Monatsmieten.", "quelle": "BGB § 551", "zitat": "drei  Monatsmieten",
         "belegt": True},
        {"aussage": "Zinsen gibt es nie.", "quelle": "BGB § 551", "zitat": "keine Zinsen", "belegt": False},
    ]}))
    urteil = pruefe(pruefer, _frage(["§ 551"]), Antwort("…", TREFFER), einzelaussagen=True)

    assert urteil["belegt"] is False  # vom Code berechnet, das "belegt": true des Modells zählt nicht
    assert [a["zitat_gefunden"] for a in urteil["aussagen"]] == [True, False]


def test_einzelaussagen_ohne_aussagen_ist_belegt_und_unbrauchbare_liste_ergibt_none():
    nichts = pruefe(_Modell('{"korrekt": true, "aussagen": []}'), _frage(["§ 551"]), Antwort("", TREFFER), True)
    kaputt = pruefe(_Modell('{"korrekt": true, "aussagen": [{"belegt": "ja"}]}'), _frage(["§ 551"]),
                    Antwort("", TREFFER), True)
    assert nichts["belegt"] is True and nichts["aussagen"] == []
    assert kaputt["belegt"] is None and kaputt["aussagen"] is None


def test_bewerte_antwort_automatische_pruefungen():
    urteil = {"korrekt": True, "belegt": True, "begruendung": ""}

    richtig = bewerte_antwort(_frage(["§ 551"]), Antwort("Ja [BGB § 551].", TREFFER), urteil)
    assert richtig["suche_richtig"] and richtig["quelle_richtig"] and richtig["nur_gefundene_zitiert"]

    fremd = bewerte_antwort(_frage(["§ 551"]), Antwort("Ja [§ 999].", TREFFER), urteil)
    assert fremd["quelle_richtig"] is False and fremd["nur_gefundene_zitiert"] is False

    ausserhalb = bewerte_antwort(_frage([], typ="ausserhalb"), Antwort("Nichts gefunden.", TREFFER), urteil)
    assert ausserhalb["suche_richtig"] is None and ausserhalb["quelle_richtig"] is None


def test_kennzahlen_antworten_trennen_suchfehler_von_modellfehlern():
    einzeln = [
        {"typ": "alltag", "suche_richtig": True, "korrekt": True, "belegt": True},
        {"typ": "alltag", "suche_richtig": False, "korrekt": False, "belegt": True},
        {"typ": "ausserhalb", "suche_richtig": None, "korrekt": True, "belegt": True},
        {"typ": "alltag", "fehler": "429"},  # zählt nirgends mit
    ]
    werte = kennzahlen_antworten(einzeln)
    assert werte["alle"]["korrekt"] == pytest.approx(2 / 3)
    assert werte["suche ok"]["korrekt"] == 1.0
    assert werte["suche daneben"]["korrekt"] == 0.0
    assert werte["ausserhalb"]["suche_richtig"] is None


def test_messe_antworten_macht_bei_netzwerkfehler_weiter():
    class _Suche:
        letzte_anfrage = ""

        def suche(self, frage, anzahl):
            return TREFFER

    class _WackligesModell:
        aufrufe = 0

        def antworte(self, system, nachricht):
            self.aufrufe += 1
            if self.aufrufe == 1:
                raise requests.HTTPError("429")
            return "Drei Monatsmieten [BGB § 551]."

    fragen = [_frage(["§ 551"], id=1), _frage(["§ 551"], id=2)]
    pruefer = _Modell('{"korrekt": true, "belegt": true, "begruendung": ""}')
    ergebnis = messe_antworten(fragen, _Suche(), _WackligesModell(), pruefer)

    assert "fehler" in ergebnis["fragen"][0]
    assert ergebnis["fragen"][1]["korrekt"] is True


def test_messe_suche_ohne_fachfragen():
    from rag_projekt.evaluation import Frage, messe_suche

    class _Suche:
        letzte_anfrage = ""

        def suche(self, frage, anzahl):
            return []

    fragen = [Frage(id=1, typ="alltag", frage="?", paragraphen=["§ 1"], kernaussage="")]
    assert set(messe_suche(_Suche(), fragen)["kennzahlen"]) == {"alle", "alltag"}


def test_fasse_zusammen():
    from rag_projekt.evaluation import fasse_zusammen

    laeufe = [{"kennzahlen": {"alle": {"mrr": 0.5}}}, {"kennzahlen": {"alle": {"mrr": 0.7}}}]
    mittel, spannweite = fasse_zusammen(laeufe)
    assert mittel["alle"]["mrr"] == pytest.approx(0.6)
    assert spannweite["alle"]["mrr"] == [0.5, 0.7]
