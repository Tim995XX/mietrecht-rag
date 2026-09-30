"""Das Sprachmodell hilft der Suche, Alltagssprache und Gesetzessprache zusammenzubringen.

Zwei Wege, beide gegen die Vokabular-Lücke, die eine Wortliste nicht schließt, weil Laien
Situationen beschreiben ("Parkett nach zehn Jahren abgelaufen") statt Begriffe zu nennen:

- Umformulieren: Vor jeder Suche übersetzt das Sprachmodell die Frage in Gesetzessprache.
  Kostet bei jeder Frage eine Anfrage.
- Beispielfragen (auch "Doc2Query" genannt): Einmalig schreibt das Sprachmodell zu jedem
  Abschnitt Fragen, wie Laien sie stellen würden. Die Suche vergleicht die Frage dann auch mit
  diesen Beispielfragen. Kostet einmalig eine Anfrage pro Abschnitt, danach nichts mehr.

Start mit:  python -m rag_projekt.anreicherung beispielfragen
"""

import json
import sys
from pathlib import Path

import requests

from rag_projekt.dokument import Dokument
from rag_projekt.llm import Sprachmodell

BEISPIELFRAGEN_DATEI = Path(__file__).resolve().parents[2] / "register" / "beispielfragen.json"

UMFORMULIER_PROMPT = """Du hilfst einer Suchmaschine für das deutsche Mietrecht (BGB §§ 535–580a).

Du bekommst die Frage eines Laien. Übersetze sie in die Sprache des Gesetzestextes: Nenne in ein
bis zwei Sätzen das Rechtsthema und die juristischen Begriffe, die in den passenden Vorschriften
stehen würden.

Regeln:
- Beantworte die Frage nicht.
- Nenne keine Paragraphennummern.
- Gib nur die Umformulierung aus, ohne Einleitung."""

BEISPIEL_PROMPT = """Du bekommst einen Abschnitt aus dem deutschen Mietrecht (BGB oder Betriebskostenverordnung).

Schreibe 8 kurze Fragen, wie Mieter oder Vermieter ohne juristische Vorkenntnisse sie stellen
würden, wenn genau dieser Abschnitt die Antwort enthält.

Regeln:
- Alltagssprache, gern mit einer konkreten Situation.
- Übernimm keine Fachbegriffe aus dem Abschnitt, sondern schreibe so, wie Laien reden.
- Decke möglichst verschiedene Fälle ab, die der Abschnitt regelt.
- Keine Paragraphennummern.
- Eine Frage pro Zeile, ohne Nummerierung und ohne weiteren Text."""


def umformuliere(frage: str, sprachmodell: Sprachmodell) -> str:
    """Die Frage in Gesetzessprache, als Ergänzung zur Originalfrage gedacht."""
    return sprachmodell.antworte(UMFORMULIER_PROMPT, frage).strip()


class Umformulierer:
    """Umformulieren mit Zwischenspeicher je Lauf, für die Evaluation.

    Die Umformulierung fällt von Lauf zu Lauf etwas anders aus. Damit Varianten (z. B. mit und
    ohne Beispielfragen) fair verglichen werden, bekommen sie in Lauf n dieselben
    Umformulierungen. Das spart außerdem Anfragen.
    """

    def __init__(self, sprachmodell: Sprachmodell, cache_ordner: Path):
        self.sprachmodell = sprachmodell
        self.cache_ordner = cache_ordner
        self.lauf = 1

    def __call__(self, frage: str) -> str:
        datei = self.cache_ordner / f"lauf_{self.lauf}.json"
        gespeichert = json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else {}
        if frage not in gespeichert:
            gespeichert[frage] = umformuliere(frage, self.sprachmodell)
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_text(json.dumps(gespeichert, ensure_ascii=False, indent=2), encoding="utf-8")
        return gespeichert[frage]


def lies_fragen(text: str) -> list[str]:
    """Holt die Fragen aus der Antwort, auch wenn das Modell doch nummeriert oder Striche setzt."""
    fragen = []
    for zeile in text.splitlines():
        zeile = zeile.strip().lstrip("-*•0123456789.) ").strip()
        if zeile.endswith("?"):
            fragen.append(zeile)
    return fragen


def lade_beispielfragen(datei: Path = BEISPIELFRAGEN_DATEI) -> dict[str, list[str]]:
    """Beispielfragen je Abschnitt, Schlüssel ist die Quelle, z. B. "BGB § 569 Abs. 1–2"."""
    return json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else {}


def erzeuge_beispielfragen(
    abschnitte: list[Dokument], sprachmodell: Sprachmodell, datei: Path = BEISPIELFRAGEN_DATEI
) -> dict[str, list[str]]:
    """Erzeugt die fehlenden Beispielfragen und speichert nach jedem Abschnitt.

    Wird das Programm unterbrochen (z. B. durch das Tageslimit), macht der nächste Start
    beim ersten fehlenden Abschnitt weiter.
    """
    fragen = lade_beispielfragen(datei)
    for nummer, abschnitt in enumerate(abschnitte, start=1):
        if abschnitt.quelle in fragen:
            continue
        nachricht = f"{abschnitt.quelle} {abschnitt.titel}\n{abschnitt.text}"
        try:
            fragen[abschnitt.quelle] = lies_fragen(sprachmodell.antworte(BEISPIEL_PROMPT, nachricht))
        except requests.RequestException as fehler:
            print(f"Abbruch bei {abschnitt.quelle}: {fehler}", file=sys.stderr)
            break
        datei.write_text(json.dumps(fragen, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[{nummer}/{len(abschnitte)}] {abschnitt.quelle}: {len(fragen[abschnitt.quelle])} Fragen", flush=True)
    return fragen


if __name__ == "__main__":
    from rag_projekt.llm import lade_sprachmodell
    from rag_projekt.loader.gesetz import lade_alle_quellen
    from rag_projekt.zerlegen import zerlege

    if sys.argv[1:] != ["beispielfragen"]:
        sys.exit("Aufruf: python -m rag_projekt.anreicherung beispielfragen")
    erzeuge_beispielfragen(zerlege(lade_alle_quellen()), lade_sprachmodell())
