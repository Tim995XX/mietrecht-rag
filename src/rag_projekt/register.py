"""Synonymliste: überbrückt die Wortschatz-Lücke zwischen Alltagssprache und Gesetzestext.

Das Embedding-Modell findet "Mietsicherheit" nicht, wenn jemand nach "Kaution" fragt.
Die Liste in register/synonyme.json ordnet Alltagswörtern die Begriffe aus dem Gesetz zu,
dazu die Paragraphen, in denen diese Begriffe stehen. Damit gibt es zwei Möglichkeiten:

(a) Frage erweitern: Vor der Suche werden die passenden Gesetzesbegriffe an die Frage angehängt.
(b) Abschnitte ergänzen: Beim Einbetten bekommt jeder Abschnitt die Alltagswörter seiner
    Paragraphen als Stichwörter. Das Sprachmodell sieht diese Stichwörter nicht.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from rag_projekt.dokument import Dokument

REGISTER_DATEI = Path(__file__).resolve().parents[2] / "register" / "synonyme.json"
PARAGRAPH = re.compile(r"§\s*(\d+[a-z]?)")


@dataclass
class Eintrag:
    alltag: list[str]
    gesetz: str
    paragraphen: list[str]

    def __post_init__(self):
        # Das Wort muss am Wortanfang stehen, darf aber weitergehen: "kaution" passt auf
        # "Kautionskonto", "mietschulden" auf "Mietschulden?". So fängt eine Zeile viele
        # Wortformen ab, ohne dass "Tod" plötzlich in "Methode" gefunden wird.
        muster = "|".join(re.escape(wort) for wort in self.alltag)
        self._muster = re.compile(rf"\b(?:{muster})", re.IGNORECASE)

    def passt_zu(self, text: str) -> bool:
        return bool(self._muster.search(text))


def lade_register(datei: Path = REGISTER_DATEI) -> list[Eintrag]:
    inhalt = json.loads(datei.read_text(encoding="utf-8"))
    return [Eintrag(**eintrag) for eintrag in inhalt["eintraege"]]


def erweitere_frage(frage: str, register: list[Eintrag]) -> str:
    """Variante (a): hängt die Gesetzesbegriffe aller passenden Einträge an die Frage an."""
    begriffe = [e.gesetz for e in register if e.passt_zu(frage)]
    return f"{frage} ({'; '.join(begriffe)})" if begriffe else frage


def stichwoerter(abschnitt: Dokument, register: list[Eintrag]) -> list[str]:
    """Variante (b): die Alltagswörter aller Einträge, die auf den Paragraphen des Abschnitts zeigen."""
    paragraph = PARAGRAPH.search(abschnitt.quelle)
    if not paragraph:
        return []
    nummer = f"§ {paragraph.group(1)}"
    woerter = [w for e in register if nummer in e.paragraphen for w in e.alltag]
    return list(dict.fromkeys(woerter))  # doppelte entfernen, Reihenfolge behalten
