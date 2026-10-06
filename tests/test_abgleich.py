"""Tests für den Abgleich zwischen Prüfer-Modell und menschlichem Urteil."""

import json

from rag_projekt.abgleich import auswerten, waehle_aus


def test_auswahl_ist_wiederholbar_und_ueberspringt_fehler():
    eintraege = [{"id": i} for i in range(20)] + [{"id": 99, "fehler": "429"}]
    erste = waehle_aus(eintraege, anzahl=5, startwert=1)
    assert erste == waehle_aus(eintraege, anzahl=5, startwert=1)
    assert len(erste) == 5 and all("fehler" not in e for e in erste)
    assert [e["id"] for e in erste] == sorted(e["id"] for e in erste)


def test_auswerten_berechnet_uebereinstimmung(tmp_path):
    lauf = tmp_path / "antworten_x.json"
    lauf.write_text(json.dumps({"fragen": [
        {"id": 1, "korrekt": True, "belegt": True, "begruendung": "passt"},
        {"id": 2, "korrekt": False, "belegt": True, "begruendung": "fehlt"},
        {"id": 3, "korrekt": True, "belegt": None, "begruendung": ""},
    ]}))
    bewertung = tmp_path / "abgleich.json"
    bewertung.write_text(json.dumps({"lauf": "antworten_x.json", "bewertungen": [
        {"id": 1, "korrekt": True, "belegt": False, "notiz": "Satz 2 steht nicht drin"},
        {"id": 2, "korrekt": False, "belegt": True, "notiz": ""},
        {"id": 3, "korrekt": None, "belegt": True, "notiz": ""},  # nicht bewertet bzw. Prüfer ohne Urteil
    ]}))

    ergebnis = auswerten(bewertung, lauf)

    assert ergebnis["korrekt"]["bewertet"] == 2
    assert ergebnis["korrekt"]["uebereinstimmung"] == 1.0
    assert ergebnis["belegt"]["bewertet"] == 2
    assert ergebnis["belegt"]["uebereinstimmung"] == 0.5
    assert [u["id"] for u in ergebnis["belegt"]["uneinig"]] == [1]
    assert ergebnis["belegt"]["uneinig"][0]["notiz"] == "Satz 2 steht nicht drin"


def test_nachpruefen_wechselt_varianten_ab_und_vergleicht(tmp_path, monkeypatch):
    import rag_projekt.abgleich as abgleich
    import rag_projekt.llm as llm
    from rag_projekt.dokument import Dokument
    from rag_projekt.evaluation import Frage

    (tmp_path / "antworten_x.json").write_text(json.dumps({"fragen": [
        {"id": 1, "antwort": "Drei Monatsmieten [BGB § 551].", "gefunden": ["BGB § 551"]},
    ]}))
    bewertung = tmp_path / "abgleich.json"
    bewertung.write_text(json.dumps({"lauf": "antworten_x.json", "bewertungen": [
        {"id": 1, "korrekt": True, "belegt": False, "notiz": ""},
    ]}))

    class _Pruefer:
        modell = "test"

        def antworte(self, system, nachricht):
            if "Zerlege" in system:  # Prüfer mit Einzelaussagen
                return '{"korrekt": true, "aussagen": [{"aussage": "x", "zitat": "", "belegt": false}]}'
            return '{"korrekt": true, "belegt": true, "begruendung": ""}'

    monkeypatch.setattr(abgleich, "ERGEBNIS_ORDNER", tmp_path)
    monkeypatch.setattr(abgleich, "lade_fragen", lambda: [Frage(1, "alltag", "Kaution?", ["§ 551"], "Drei.")])
    monkeypatch.setattr(abgleich, "lade_mietrecht", lambda: [])
    monkeypatch.setattr(abgleich, "zerlege", lambda _: [Dokument(text="Drei Monatsmieten.", quelle="BGB § 551")])
    monkeypatch.setattr(llm, "lade_sprachmodell", lambda pruefer: _Pruefer())

    ergebnis = abgleich.nachpruefen(bewertung, wiederholungen=2)

    assert [l["variante"] for l in ergebnis["laeufe"]] == ["bisher", "einzelaussagen"] * 2
    assert [l["vergleich"]["belegt"]["uebereinstimmung"] for l in ergebnis["laeufe"]] == [0.0, 1.0] * 2
