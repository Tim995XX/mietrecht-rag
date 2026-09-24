"""Misst, wie gut Suche und Antworten sind, anhand des Fragenkatalogs in evaluation/fragen.json.

Start mit:  python -m rag_projekt.evaluation suche
"""

import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from rag_projekt.suche import MODELL, Suche

EVALUATION_ORDNER = Path(__file__).resolve().parents[2] / "evaluation"
FRAGEN_DATEI = EVALUATION_ORDNER / "fragen.json"
ERGEBNIS_ORDNER = EVALUATION_ORDNER / "ergebnisse"

# "§ 558", "§558", "§ 558 Abs. 1" (auch mit schmalen Leerzeichen wie U+202F) → "§ 558"
PARAGRAPH = re.compile(r"§\s*(\d+[a-z]?)")
TYPEN = ("alltag", "fachlich")  # Fragen vom Typ "ausserhalb" haben keinen richtigen Paragraphen
SUCHTIEFE = 10


@dataclass
class Frage:
    id: int
    typ: str
    frage: str
    paragraphen: list[str]
    kernaussage: str


def lade_fragen(datei: Path = FRAGEN_DATEI) -> list[Frage]:
    return [Frage(**eintrag) for eintrag in json.loads(datei.read_text(encoding="utf-8"))]


def paragraphen_in(text: str) -> list[str]:
    """Alle Paragraphen, die in einem Text genannt werden, einheitlich geschrieben."""
    return [f"§ {nummer}" for nummer in PARAGRAPH.findall(text)]


def rang(frage: Frage, quellen: list[str]) -> int | None:
    """Auf welchem Platz (ab 1) steht der erste Abschnitt aus einem richtigen Paragraphen?"""
    for platz, quelle in enumerate(quellen, start=1):
        if set(paragraphen_in(quelle)) & set(frage.paragraphen):
            return platz
    return None


def kennzahlen(raenge: list[int | None]) -> dict[str, float]:
    """Treffer@1/3/5 (Anteil der Fragen) und MRR (mittlerer Kehrwert des Rangs)."""
    anzahl = len(raenge)
    werte = {f"treffer@{k}": sum(r is not None and r <= k for r in raenge) / anzahl for k in (1, 3, 5)}
    werte["mrr"] = sum(1 / r for r in raenge if r is not None) / anzahl
    return werte


def messe_suche(suche: Suche, fragen: list[Frage]) -> dict:
    """Sucht zu jeder Frage und wertet aus, wo der richtige Paragraph landet."""
    einzeln = []
    for frage in fragen:
        if frage.typ not in TYPEN:
            continue
        quellen = [t.abschnitt.quelle for t in suche.suche(frage.frage, SUCHTIEFE)]
        einzeln.append({"id": frage.id, "typ": frage.typ, "frage": frage.frage,
                        "erwartet": frage.paragraphen, "rang": rang(frage, quellen),
                        "gefunden": quellen[:5]})

    gesamt = {"alle": kennzahlen([e["rang"] for e in einzeln])}
    for typ in TYPEN:
        gesamt[typ] = kennzahlen([e["rang"] for e in einzeln if e["typ"] == typ])
    return {"kennzahlen": gesamt, "fragen": einzeln}


def speichere(ergebnis: dict, art: str, einstellungen: dict) -> Path:
    """Legt das Ergebnis mit Zeitstempel in evaluation/ergebnisse/ ab."""
    ERGEBNIS_ORDNER.mkdir(parents=True, exist_ok=True)
    zeit = datetime.now()
    datei = ERGEBNIS_ORDNER / f"{art}_{zeit:%Y-%m-%d_%H%M}.json"
    inhalt = {"zeitpunkt": zeit.isoformat(timespec="seconds"), "einstellungen": einstellungen, **ergebnis}
    datei.write_text(json.dumps(inhalt, ensure_ascii=False, indent=2), encoding="utf-8")
    return datei


def zeige_kennzahlen(kennzahlen_je_gruppe: dict[str, dict[str, float]]):
    namen = list(next(iter(kennzahlen_je_gruppe.values())))
    print(f"{'':10}" + "".join(f"{n:>12}" for n in namen))
    for gruppe, werte in kennzahlen_je_gruppe.items():
        print(f"{gruppe:10}" + "".join(f"{werte[n]:>12.2f}" for n in namen))


def main_suche():
    from rag_projekt.loader.gesetz import lade_mietrecht
    from rag_projekt.zerlegen import MAX_WOERTER, zerlege

    fragen = lade_fragen()
    ergebnis = messe_suche(Suche(zerlege(lade_mietrecht())), fragen)

    print("\nNicht unter den ersten 5:")
    for e in ergebnis["fragen"]:
        if e["rang"] is None or e["rang"] > 5:
            platz = f"Platz {e['rang']}" if e["rang"] else f"nicht unter {SUCHTIEFE}"
            print(f"  [{e['id']:2}] {e['frage']}  → {', '.join(e['erwartet'])}: {platz}")
    print()
    zeige_kennzahlen(ergebnis["kennzahlen"])

    datei = speichere(ergebnis, "suche", {"modell": MODELL, "max_woerter": MAX_WOERTER})
    print(f"\nGespeichert: {datei.relative_to(EVALUATION_ORDNER.parent)}")


if __name__ == "__main__":
    if sys.argv[1:] != ["suche"]:
        sys.exit("Aufruf: python -m rag_projekt.evaluation suche")
    main_suche()
