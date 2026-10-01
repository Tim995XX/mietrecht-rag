"""Loader für Gesetze von gesetze-im-internet.de.

Jedes Gesetz gibt es dort als ZIP-Datei mit einer XML-Datei darin,
z. B. https://www.gesetze-im-internet.de/bgb/xml.zip
"""

import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import requests

from rag_projekt.dokument import Dokument

BASIS_URL = "https://www.gesetze-im-internet.de/{kuerzel}/xml.zip"
DATEN_ORDNER = Path(__file__).resolve().parents[3] / "daten"


def lade_gesetz_xml(kuerzel: str, ordner: Path = DATEN_ORDNER) -> bytes:
    """Gibt die XML-Datei eines Gesetzes zurück und lädt sie nur beim ersten Mal herunter."""
    zip_pfad = ordner / f"{kuerzel}.zip"
    if not zip_pfad.exists():
        antwort = requests.get(BASIS_URL.format(kuerzel=kuerzel), timeout=30)
        antwort.raise_for_status()
        ordner.mkdir(parents=True, exist_ok=True)
        zip_pfad.write_bytes(antwort.content)

    with zipfile.ZipFile(zip_pfad) as archiv:
        xml_name = next(name for name in archiv.namelist() if name.endswith(".xml"))
        return archiv.read(xml_name)


def _element_zu_text(element: ET.Element) -> str:
    """Wandelt ein XML-Element samt Unterelementen in lesbaren Text um.

    Aufzählungen (<DT> = Nummer, <DD> = Inhalt) kommen dabei auf eigene Zeilen.
    Nach einem Satzteil (<LA>) kommt ein Leerzeichen, weil zwei davon im XML direkt
    aneinanderstoßen können (BetrKV § 2: "des Grundstücks,</LA><LA>hierzu gehört").
    """
    teile = [element.text or ""]
    for kind in element:
        if kind.tag == "DT":
            teile.append("\n" + _element_zu_text(kind) + " ")
        else:
            teile.append(_element_zu_text(kind))
        if kind.tag == "DL":
            teile.append("\n")
        elif kind.tag == "LA":
            teile.append(" ")
        teile.append(kind.tail or "")
    return "".join(teile)


def _bereinige(text: str) -> str:
    """Entfernt doppelte Leerzeichen und leere Zeilen."""
    zeilen = (re.sub(r"\s+", " ", zeile).strip() for zeile in text.split("\n"))
    return "\n".join(zeile for zeile in zeilen if zeile)


def _ohne_gemeinsame_ebenen(gliederungen: list[list[str]]) -> list[list[str]]:
    """Entfernt die vorderen Ebenen, die alle Paragraphen gemeinsam haben.

    Im Mietrecht stehen alle Paragraphen unter "Recht der Schuldverhältnisse › Einzelne
    Schuldverhältnisse › Mietvertrag, Pachtvertrag". Das unterscheidet sie nicht voneinander
    und würde nur jeden eingebetteten Text um dieselben Wörter verlängern.
    """
    gemeinsam = 0
    while gliederungen and all(
        len(g) > gemeinsam and g[gemeinsam] == gliederungen[0][gemeinsam] for g in gliederungen
    ):
        gemeinsam += 1
    return [g[gemeinsam:] for g in gliederungen]


def parse_gesetz(xml_daten: bytes, von: str, bis: str) -> list[Dokument]:
    """Liest alle Paragraphen von `von` bis `bis` (jeweils einschließlich) aus.

    `von` und `bis` werden so angegeben, wie sie im Gesetz stehen, z. B. "§ 535".
    Die Paragraphen stehen in der XML-Datei in Gesetzesreihenfolge, deshalb
    sammeln wir einfach ab `von` und hören nach `bis` auf.

    Die Gliederung (Buch, Abschnitt, Titel, Kapitel ...) steht in eigenen <norm>-Einträgen
    vor den Paragraphen. Ihre Kennzahl hat 3 Ziffern je Ebene ("020080050020" = 4. Ebene).
    Wir merken uns beim Durchlaufen die Titel der aktuellen Ebenen; jeder Paragraph
    bekommt die Ebenen, unter denen er steht.
    """
    wurzel = ET.fromstring(xml_daten)
    dokumente = []
    gliederungen = []
    ebenen: list[str] = []  # Titel der aktuellen Gliederungsebenen, oberste zuerst
    im_bereich = False

    for norm in wurzel.iter("norm"):
        einheit = norm.find("metadaten/gliederungseinheit")
        if einheit is not None:
            tiefe = len(einheit.findtext("gliederungskennzahl", "")) // 3
            titel = _bereinige(einheit.findtext("gliederungstitel", "")).replace("\n", " ")
            ebenen = ebenen[: tiefe - 1] + [titel]

        bezeichnung = norm.findtext("metadaten/enbez")
        if bezeichnung == von:
            im_bereich = True
        if not im_bereich:
            continue

        inhalt = norm.find("textdaten/text/Content")
        if inhalt is not None:
            absaetze = [_bereinige(_element_zu_text(p)) for p in inhalt.findall("P")]
            text = "\n".join(a for a in absaetze if a)
            if text:
                gesetz = norm.findtext("metadaten/jurabk")
                dokumente.append(
                    Dokument(
                        text=text,
                        quelle=f"{gesetz} {bezeichnung}",
                        titel=norm.findtext("metadaten/titel") or "",
                    )
                )
                gliederungen.append(list(ebenen))

        if bezeichnung == bis:
            break

    for dokument, gliederung in zip(dokumente, _ohne_gemeinsame_ebenen(gliederungen)):
        dokument.gliederung = " › ".join(gliederung)
    return dokumente


def lade_mietrecht() -> list[Dokument]:
    """Das Mietrecht des BGB: §§ 535 bis 580a."""
    return parse_gesetz(lade_gesetz_xml("bgb"), von="§ 535", bis="§ 580a")


def lade_betriebskosten() -> list[Dokument]:
    """Die Betriebskostenverordnung: welche Nebenkosten auf Mieter umgelegt werden dürfen.

    Nebenkosten sind das häufigste Thema der Mieterberatung (siehe PLAN.md, Etappe 4),
    das BGB regelt aber nur Abrechnung und Fristen, nicht die einzelnen Kostenarten.
    """
    return parse_gesetz(lade_gesetz_xml("betrkv"), von="§ 1", bis="§ 2")


def lade_alle_quellen() -> list[Dokument]:
    """Alles, was die Anwendung durchsucht: Mietrecht des BGB und Betriebskostenverordnung.

    Die Evaluation misst bewusst weiter nur mit lade_mietrecht(), damit ihre Zahlen mit den
    bisherigen Läufen vergleichbar bleiben.
    """
    return lade_mietrecht() + lade_betriebskosten()


if __name__ == "__main__":
    paragraphen = lade_mietrecht()
    print(f"{len(paragraphen)} Paragraphen geladen.\n")
    for dokument in paragraphen[:2]:
        print(f"--- {dokument.quelle}: {dokument.titel} ---")
        print(dokument.text, "\n")
