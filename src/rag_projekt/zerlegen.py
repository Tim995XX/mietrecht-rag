"""Zerlegt Dokumente in Abschnitte, die klein genug für die Suche sind.

Embedding-Modelle verarbeiten nur eine begrenzte Textmenge, und ein kurzer Text
mit einem Thema lässt sich besser finden als ein langer mit vielen Themen.
Deshalb teilen wir lange Paragraphen an ihren Absätzen "(1)", "(2)", ...
"""

import re

from rag_projekt.dokument import Dokument

MAX_WOERTER = 200

# Ein neuer Absatz beginnt am Zeilenanfang mit "(1) ", "(2) ", "(1a) " usw.
# Aufzählungen ("1.", "2.") beginnen nicht so und bleiben beim Absatz davor.
ABSATZ_ANFANG = re.compile(r"\n(?=\(\d+[a-z]?\) )")
ABSATZ_NUMMER = re.compile(r"\((\d+[a-z]?)\) ")


def _wortzahl(text: str) -> int:
    return len(text.split())


def _absatz_bezeichnung(absaetze: list[str]) -> str:
    """Macht aus einer Gruppe von Absätzen z. B. "Abs. 2" oder "Abs. 1–3"."""
    erste = ABSATZ_NUMMER.match(absaetze[0])
    letzte = ABSATZ_NUMMER.match(absaetze[-1])
    if erste is None or letzte is None:
        return ""
    if erste.group(1) == letzte.group(1):
        return f"Abs. {erste.group(1)}"
    return f"Abs. {erste.group(1)}–{letzte.group(1)}"


def zerlege_dokument(dokument: Dokument, max_woerter: int = MAX_WOERTER) -> list[Dokument]:
    """Teilt ein Dokument an Absatzgrenzen in Abschnitte mit höchstens `max_woerter` Wörtern.

    Aufeinanderfolgende Absätze werden zusammengefasst, solange sie gemeinsam unter
    der Grenze bleiben. Ein einzelner Absatz über der Grenze wird nicht weiter
    zerschnitten, damit kein Satz auseinandergerissen wird.
    """
    if _wortzahl(dokument.text) <= max_woerter:
        return [dokument]

    gruppen: list[list[str]] = []
    for absatz in ABSATZ_ANFANG.split(dokument.text):
        if gruppen and _wortzahl("\n".join(gruppen[-1] + [absatz])) <= max_woerter:
            gruppen[-1].append(absatz)
        else:
            gruppen.append([absatz])

    if len(gruppen) == 1:
        return [dokument]

    return [
        Dokument(
            text="\n".join(gruppe),
            quelle=f"{dokument.quelle} {_absatz_bezeichnung(gruppe)}".strip(),
            titel=dokument.titel,
        )
        for gruppe in gruppen
    ]


def zerlege(dokumente: list[Dokument], max_woerter: int = MAX_WOERTER) -> list[Dokument]:
    """Zerlegt alle Dokumente und gibt die Abschnitte in derselben Reihenfolge zurück."""
    return [abschnitt for d in dokumente for abschnitt in zerlege_dokument(d, max_woerter)]


if __name__ == "__main__":
    from rag_projekt.loader.gesetz import lade_mietrecht

    paragraphen = lade_mietrecht()
    abschnitte = zerlege(paragraphen)
    print(f"{len(paragraphen)} Paragraphen → {len(abschnitte)} Abschnitte.")
    print(f"Längster Abschnitt: {max(_wortzahl(a.text) for a in abschnitte)} Wörter.\n")
    for abschnitt in abschnitte:
        if abschnitt.quelle.startswith("BGB § 569 "):
            print(f"--- {abschnitt.quelle} ({_wortzahl(abschnitt.text)} Wörter) ---")
