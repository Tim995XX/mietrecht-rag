"""Zerlegt Dokumente in Abschnitte, die klein genug für die Suche sind.

Embedding-Modelle verarbeiten nur eine begrenzte Textmenge, und ein kurzer Text
mit einem Thema lässt sich besser finden als ein langer mit vielen Themen.
Deshalb teilen wir lange Paragraphen an ihren Absätzen "(1)", "(2)", ...
Hat ein Paragraph keine Absätze, aber eine lange Aufzählung (BetrKV § 2 mit 17 Kostenarten),
teilen wir an den Nummern "1.", "2.", ...
"""

import re

from rag_projekt.dokument import Dokument

MAX_WOERTER = 200

# Ein neuer Absatz beginnt am Zeilenanfang mit "(1) ", "(2) ", "(1a) " usw.
# Aufzählungen ("1.", "2.") beginnen nicht so und bleiben beim Absatz davor.
ABSATZ_ANFANG = re.compile(r"\n(?=\(\d+[a-z]?\) )")
ABSATZ_NUMMER = re.compile(r"\((\d+[a-z]?)\) ")

# Eine neue Nummer beginnt am Zeilenanfang mit "1. ", "2. " usw.
# Der Einleitungssatz davor ("Betriebskosten im Sinne von § 1 sind:") wird mit Nummer 1 gruppiert.
NUMMER_ANFANG = re.compile(r"\n(?=\d+\. )")
NUMMER = re.compile(r"(\d+)\. ")

# (Trennmuster, Muster für die Nummer, Kürzel in der Quelle), in dieser Reihenfolge versucht
GLIEDERUNGEN = [(ABSATZ_ANFANG, ABSATZ_NUMMER, "Abs."), (NUMMER_ANFANG, NUMMER, "Nr.")]


def _wortzahl(text: str) -> int:
    return len(text.split())


def _bezeichnung(teile: list[str], nummer: re.Pattern, kuerzel: str) -> str:
    """Macht aus einer Gruppe von Teilen z. B. "Abs. 2", "Abs. 1–3" oder "Nr. 1–3".

    Teile ohne Nummer (ein Einleitungssatz) zählen nicht mit.
    """
    nummern = [treffer.group(1) for teil in teile if (treffer := nummer.match(teil))]
    if not nummern:
        return ""
    if nummern[0] == nummern[-1]:
        return f"{kuerzel} {nummern[0]}"
    return f"{kuerzel} {nummern[0]}–{nummern[-1]}"


def _gruppiere(teile: list[str], max_woerter: int) -> list[list[str]]:
    """Fasst aufeinanderfolgende Teile zusammen, solange sie gemeinsam unter der Grenze bleiben."""
    gruppen: list[list[str]] = []
    for teil in teile:
        if gruppen and _wortzahl("\n".join(gruppen[-1] + [teil])) <= max_woerter:
            gruppen[-1].append(teil)
        else:
            gruppen.append([teil])
    return gruppen


def zerlege_dokument(dokument: Dokument, max_woerter: int = MAX_WOERTER) -> list[Dokument]:
    """Teilt ein Dokument an Absatzgrenzen in Abschnitte mit höchstens `max_woerter` Wörtern.

    Aufeinanderfolgende Absätze werden zusammengefasst, solange sie gemeinsam unter
    der Grenze bleiben. Ein einzelner Absatz über der Grenze wird nicht weiter
    zerschnitten, damit kein Satz auseinandergerissen wird. Gibt es keine Absätze,
    wird genauso an den Nummern einer Aufzählung geteilt.
    """
    if _wortzahl(dokument.text) <= max_woerter:
        return [dokument]

    for trenner, nummer, kuerzel in GLIEDERUNGEN:
        gruppen = _gruppiere(trenner.split(dokument.text), max_woerter)
        if len(gruppen) > 1:
            return [
                Dokument(
                    text="\n".join(gruppe),
                    quelle=f"{dokument.quelle} {_bezeichnung(gruppe, nummer, kuerzel)}".strip(),
                    titel=dokument.titel,
                )
                for gruppe in gruppen
            ]
    return [dokument]


def zerlege(dokumente: list[Dokument], max_woerter: int = MAX_WOERTER) -> list[Dokument]:
    """Zerlegt alle Dokumente und gibt die Abschnitte in derselben Reihenfolge zurück."""
    return [abschnitt for d in dokumente for abschnitt in zerlege_dokument(d, max_woerter)]


if __name__ == "__main__":
    from rag_projekt.loader.gesetz import lade_alle_quellen

    paragraphen = lade_alle_quellen()
    abschnitte = zerlege(paragraphen)
    print(f"{len(paragraphen)} Paragraphen → {len(abschnitte)} Abschnitte.")
    print(f"Längster Abschnitt: {max(_wortzahl(a.text) for a in abschnitte)} Wörter.\n")
    for abschnitt in abschnitte:
        if abschnitt.quelle.startswith("BetrKV § 2"):
            print(f"--- {abschnitt.quelle} ({_wortzahl(abschnitt.text)} Wörter) ---")
