"""Tests für den Gesetzes-Loader.

Die Tests arbeiten mit einem kleinen, selbst gebauten Mini-Gesetz statt mit dem
echten BGB. So laufen sie schnell, ohne Internet und liefern immer dasselbe Ergebnis.
"""

import io
import xml.etree.ElementTree as ET
import zipfile

import pytest

from rag_projekt.loader import gesetz
from rag_projekt.loader.gesetz import (
    _bereinige,
    _element_zu_text,
    lade_gesetz_xml,
    parse_gesetz,
)

# Aufbau wie bei gesetze-im-internet.de: <norm> → <metadaten> + <textdaten>.
MINI_GESETZ = """<?xml version="1.0" encoding="UTF-8"?>
<dokumente>
  <norm><metadaten><jurabk>BGB</jurabk><enbez>§ 1</enbez><titel>Davor</titel></metadaten>
    <textdaten><text><Content><P>Gehört nicht dazu.</P></Content></text></textdaten></norm>
  <norm><metadaten><jurabk>BGB</jurabk><enbez>§ 2</enbez><titel>Erster</titel></metadaten>
    <textdaten><text><Content>
      <P>(1) Satz   eins.</P>
      <P>(2) Satz zwei.</P>
    </Content></text></textdaten></norm>
  <norm><metadaten><jurabk>BGB</jurabk><enbez>§ 3</enbez></metadaten>
    <textdaten><text><Content><P>Paragraph ohne Titel.</P></Content></text></textdaten></norm>
  <norm><metadaten><jurabk>BGB</jurabk><enbez>§ 3a</enbez><titel>Ohne Text</titel></metadaten>
    <textdaten/></norm>
  <norm><metadaten><jurabk>BGB</jurabk><enbez>§ 4</enbez><titel>Mit Liste</titel></metadaten>
    <textdaten><text><Content><P>Gilt nicht für <DL><DT>1.</DT><DD><LA>Keller,</LA></DD><DT>2.</DT><DD><LA>Garagen.</LA></DD></DL></P></Content></text></textdaten></norm>
  <norm><metadaten><jurabk>BGB</jurabk><enbez>§ 5</enbez><titel>Danach</titel></metadaten>
    <textdaten><text><Content><P>Gehört auch nicht dazu.</P></Content></text></textdaten></norm>
</dokumente>
""".encode("utf-8")


# --- Hilfsfunktionen ---------------------------------------------------------


def test_bereinige_entfernt_doppelte_leerzeichen_und_leere_zeilen():
    assert _bereinige("  a   b \n\n   \n c\td  ") == "a b\nc d"


def test_element_zu_text_setzt_aufzaehlungen_auf_eigene_zeilen():
    element = ET.fromstring(
        "<P>Gilt für <DL><DT>1.</DT><DD>Keller,</DD><DT>2.</DT><DD>Garagen.</DD></DL></P>"
    )
    assert _bereinige(_element_zu_text(element)) == "Gilt für\n1. Keller,\n2. Garagen."


def test_element_zu_text_trennt_aneinanderstossende_satzteile():
    # So steht es in BetrKV § 2: zwei <LA> ohne Leerzeichen dazwischen
    element = ET.fromstring("<DD><LA>des Grundstücks,</LA><LA>hierzu gehört die Grundsteuer;</LA></DD>")
    assert _bereinige(_element_zu_text(element)) == "des Grundstücks, hierzu gehört die Grundsteuer;"


# --- parse_gesetz ------------------------------------------------------------


@pytest.fixture
def dokumente():
    return parse_gesetz(MINI_GESETZ, von="§ 2", bis="§ 4")


def test_nur_paragraphen_im_bereich_einschliesslich_grenzen(dokumente):
    # § 3a fehlt, weil er keinen Text hat.
    assert [d.quelle for d in dokumente] == ["BGB § 2", "BGB § 3", "BGB § 4"]


def test_absaetze_stehen_auf_eigenen_zeilen(dokumente):
    assert dokumente[0].text == "(1) Satz eins.\n(2) Satz zwei."
    assert dokumente[0].titel == "Erster"


def test_fehlender_titel_wird_leerer_text(dokumente):
    assert dokumente[1].titel == ""


def test_aufzaehlung_im_paragraphen(dokumente):
    assert dokumente[2].text == "Gilt nicht für\n1. Keller,\n2. Garagen."


def test_unbekannter_startparagraph_liefert_nichts():
    assert parse_gesetz(MINI_GESETZ, von="§ 99", bis="§ 100") == []


def test_ohne_gliederung_im_xml_bleibt_sie_leer(dokumente):
    assert [d.gliederung for d in dokumente] == ["", "", ""]


def _einheit(kennzahl: str, titel: str) -> str:
    """Eine Gliederungseinheit, wie sie im XML vor den Paragraphen steht."""
    return (f"<norm><metadaten><jurabk>BGB</jurabk><gliederungseinheit><gliederungskennzahl>{kennzahl}"
            f"</gliederungskennzahl><gliederungstitel>{titel}</gliederungstitel></gliederungseinheit>"
            "</metadaten></norm>")


def _paragraph(nummer: str) -> str:
    return (f"<norm><metadaten><jurabk>BGB</jurabk><enbez>§ {nummer}</enbez></metadaten>"
            f"<textdaten><text><Content><P>Text {nummer}.</P></Content></text></textdaten></norm>")


GEGLIEDERTES_GESETZ = ("<dokumente>" + "".join([
    _einheit("010", "Buch eins"),
    _paragraph("1"),
    _einheit("020", "Schuldrecht"),
    _einheit("020010", "Miete"),
    _einheit("020010010", "Allgemeines"),
    _paragraph("2"),
    _einheit("020010020", "Wohnraum"),
    _einheit("020010020010", "Die\n   Miete"),
    _paragraph("3"),
    _einheit("020010030", "Andere Sachen"),
    _paragraph("4"),
]) + "</dokumente>").encode("utf-8")


def test_gliederung_ohne_gemeinsame_ebenen():
    # "Schuldrecht › Miete" haben alle drei gemeinsam → weggelassen; "Buch eins" ist vorbei
    dokumente = parse_gesetz(GEGLIEDERTES_GESETZ, von="§ 2", bis="§ 4")
    assert [d.gliederung for d in dokumente] == ["Allgemeines", "Wohnraum › Die Miete", "Andere Sachen"]


def test_gliederung_eines_einzelnen_paragraphen_ist_leer():
    # Bei nur einem Paragraphen ist alles gemeinsam
    assert parse_gesetz(GEGLIEDERTES_GESETZ, von="§ 3", bis="§ 3")[0].gliederung == ""


# --- lade_gesetz_xml ---------------------------------------------------------


def _als_zip(xml_daten: bytes) -> bytes:
    """Verpackt XML-Daten so, wie gesetze-im-internet.de sie ausliefert."""
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as archiv:
        archiv.writestr("BJNR001950896.xml", xml_daten)
    return puffer.getvalue()


class _FalscheAntwort:
    """Ersetzt die Antwort von requests.get, damit kein echter Download passiert."""

    def __init__(self, inhalt: bytes):
        self.content = inhalt

    def raise_for_status(self):
        pass


def test_laedt_herunter_und_speichert_zip(tmp_path, monkeypatch):
    aufgerufene_urls = []

    def falsches_get(url, timeout):
        aufgerufene_urls.append(url)
        return _FalscheAntwort(_als_zip(MINI_GESETZ))

    monkeypatch.setattr(gesetz.requests, "get", falsches_get)

    assert lade_gesetz_xml("bgb", ordner=tmp_path) == MINI_GESETZ
    assert aufgerufene_urls == ["https://www.gesetze-im-internet.de/bgb/xml.zip"]
    assert (tmp_path / "bgb.zip").exists()


def test_nutzt_vorhandene_zip_ohne_download(tmp_path, monkeypatch):
    (tmp_path / "bgb.zip").write_bytes(_als_zip(MINI_GESETZ))

    def verbotenes_get(url, timeout):
        raise AssertionError("Es darf nichts heruntergeladen werden.")

    monkeypatch.setattr(gesetz.requests, "get", verbotenes_get)

    assert lade_gesetz_xml("bgb", ordner=tmp_path) == MINI_GESETZ
