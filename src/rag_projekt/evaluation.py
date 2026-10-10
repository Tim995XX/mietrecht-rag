"""Misst, wie gut Suche und Antworten sind, anhand des Fragenkatalogs in evaluation/fragen.json.

Start mit:  python -m rag_projekt.evaluation suche
            python -m rag_projekt.evaluation antworten [--anzahl N]
Mit --synonyme frage|abschnitte|beide wird die Synonymliste eingeschaltet (siehe register.py).
Mit --fragen evaluation/holdout.json wird ein anderer Fragenkatalog gemessen.
Weitere Bausteine: --umformulieren, --beispielfragen (siehe anreicherung.py), --stichwortsuche, --gliederung
(BM25, siehe bm25.py), --reranker; nur für antworten: --ganze-paragraphen (siehe antwort.ergaenze_paragraphen);
--wiederholungen N misst die Suche N-mal (nötig, sobald das Sprachmodell mitspielt).
"""

import argparse
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import requests

from rag_projekt.antwort import (
    PROMPTS,
    SELBSTPRUEFUNG,
    SYSTEM_PROMPT,
    Antwort,
    beantworte,
    formatiere_abschnitte,
    paragraphen_in,
    zitierte_paragraphen,
)
from rag_projekt.llm import Sprachmodell
from rag_projekt.suche import KANDIDATEN, MODELL, RERANKER, SYNONYM_MODI, Suche

EVALUATION_ORDNER = Path(__file__).resolve().parents[2] / "evaluation"
FRAGEN_DATEI = EVALUATION_ORDNER / "fragen.json"
ERGEBNIS_ORDNER = EVALUATION_ORDNER / "ergebnisse"
UMFORMULIER_ORDNER = ERGEBNIS_ORDNER / "umformulierungen"  # je Lauf dieselben für alle Varianten

# "BetrKV § 2 Nr. 11–14" → {11, 12, 13, 14}; "BetrKV § 2 Nr. 17" → {17}
NUMMERN = re.compile(r"Nr\.\s*(\d+)(?:–(\d+))?")
QUELLEN = ("bgb", "alle")  # nur BGB-Mietrecht (wie alle Messungen bis 2026-09-30) oder BGB + BetrKV
TYPEN = ("alltag", "fachlich")  # Fragen vom Typ "ausserhalb" haben keinen richtigen Paragraphen
SUCHTIEFE = 10

PRUEFER_PROMPT = """Du prüfst Antworten eines Frage-Antwort-Systems zum deutschen Mietrecht.

Du bekommst die Frage, die erwartete Kernaussage, die Gesetzesabschnitte, die dem System
vorlagen, und seine Antwort. Beurteile zwei Dinge:

- "korrekt": Enthält die Antwort die erwartete Kernaussage sinngemäß, ohne ihr zu widersprechen?
  Soll das System laut Kernaussage sagen, dass es nichts gefunden hat, ist die Antwort korrekt,
  wenn sie genau das tut und keine Regel behauptet.
- "belegt": Steht jede rechtliche Aussage der Antwort auch in den Gesetzesabschnitten?
  Wissen, das nicht in den Abschnitten steht, gilt als nicht belegt, auch wenn es stimmt.
  Eine Antwort, die nur sagt, dass nichts gefunden wurde, ist belegt.

Antworte nur mit JSON in dieser Form:
{"korrekt": true, "belegt": true, "begruendung": "ein Satz"}"""

# Prüfer mit Einzelaussagen (PLAN.md, Etappe 4, Schritt 4): Der Prüfer oben sagt bei "belegt"
# fast immer ja und übernimmt dabei die Deutung der Antwort. Hier zerlegt er die Antwort zuerst
# in einzelne Aussagen und sucht für jede die Stelle im Gesetzestext. "belegt" für die ganze
# Antwort rechnet danach der Code aus (alle Aussagen belegt), nicht das Modell.
EINZELAUSSAGEN_PROMPT = """Du prüfst Antworten eines Frage-Antwort-Systems zum deutschen Mietrecht.

Du bekommst die Frage, die erwartete Kernaussage, die Gesetzesabschnitte, die dem System
vorlagen, und seine Antwort. Gehe so vor:

1. Zerlege die Antwort in einzelne Aussagen. Eine Aussage ist jede rechtliche Behauptung, Frist,
   Zahl, Rechnung oder Schlussfolgerung, auch wenn keine Quelle dabeisteht. Der Hinweis, dass in
   den Abschnitten nichts gefunden wurde, ist keine Aussage.
2. Prüfe jede Aussage für sich gegen den Wortlaut der Gesetzesabschnitte, nicht gegen dein
   eigenes Wissen und nicht gegen die Begründung in der Antwort:
   - Nenne den Abschnitt und zitiere wörtlich die Stelle, aus der die Aussage folgt.
   - Die Aussage ist nur belegt, wenn sie aus dieser Stelle folgt, mit allen Voraussetzungen.
     Lässt die Aussage Voraussetzungen der Stelle weg oder wendet sie die Stelle auf einen Fall
     an, den diese nicht regelt, ist sie nicht belegt. Eine Zahl oder Rechnung ist nur belegt,
     wenn sie sich aus dem Wortlaut richtig ergibt.
   - Gibt es keine solche Stelle, ist die Aussage nicht belegt, auch wenn sie stimmt oder eine
     Quelle in Klammern dahintersteht.
3. Beurteile außerdem "korrekt": Enthält die Antwort die erwartete Kernaussage sinngemäß, ohne
   ihr zu widersprechen? Soll das System laut Kernaussage sagen, dass es nichts gefunden hat, ist
   die Antwort korrekt, wenn sie genau das tut und keine Regel behauptet.

Antworte nur mit JSON in dieser Form:
{"aussagen": [{"aussage": "...", "quelle": "BGB § 100 Abs. 1", "zitat": "wörtliche Stelle", "belegt": true}],
 "korrekt": true, "begruendung": "ein Satz"}"""


@dataclass
class Frage:
    id: int
    typ: str
    frage: str
    paragraphen: list[str]
    kernaussage: str
    # Nur für BetrKV § 2: die Nummer(n) der Aufzählung, in der die Antwort steht. § 2 ist in
    # 7 Abschnitte geteilt, der Paragraph allein sagt also nicht, ob der richtige gefunden wurde.
    nummern: list[int] = field(default_factory=list)


def lade_fragen(datei: Path = FRAGEN_DATEI) -> list[Frage]:
    return [Frage(**eintrag) for eintrag in json.loads(datei.read_text(encoding="utf-8"))]


def nummern_in(quelle: str) -> set[int] | None:
    """Die Nummern, die ein Abschnitt umfasst, oder None, wenn er nicht nach Nummern geteilt ist."""
    treffer = NUMMERN.search(quelle)
    if treffer is None:
        return None
    erste = int(treffer.group(1))
    return set(range(erste, int(treffer.group(2) or erste) + 1))


def rang(frage: Frage, quellen: list[str]) -> int | None:
    """Auf welchem Platz (ab 1) steht der erste Abschnitt aus einem richtigen Paragraphen?

    Nennt die Frage Nummern, muss ein nach Nummern geteilter Abschnitt eine davon enthalten.
    """
    for platz, quelle in enumerate(quellen, start=1):
        if not set(paragraphen_in(quelle)) & set(frage.paragraphen):
            continue
        bereich = nummern_in(quelle)
        if frage.nummern and bereich is not None and not bereich & set(frage.nummern):
            continue
        return platz
    return None


def messe_naehe(suche: Suche, fragen: list[Frage]) -> list[dict]:
    """Je Frage (auch "außerhalb") die besten Kosinus-Werte, Grundlage für einen Schwellenwert."""
    werte = []
    for frage in fragen:
        suche.suche(frage.frage)
        werte.append({"id": frage.id, "typ": frage.typ, "frage": frage.frage, **suche.letzte_naehe})
    return werte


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
        start = time.perf_counter()
        quellen = [t.abschnitt.quelle for t in suche.suche(frage.frage, SUCHTIEFE)]
        einzeln.append({"id": frage.id, "typ": frage.typ, "frage": frage.frage,
                        "erwartet": frage.paragraphen, "rang": rang(frage, quellen),
                        "gefunden": quellen[:5], "anfrage": suche.letzte_anfrage,
                        "sekunden": round(time.perf_counter() - start, 3)})

    gesamt = {"alle": kennzahlen([e["rang"] for e in einzeln])}
    for typ in TYPEN:
        raenge = [e["rang"] for e in einzeln if e["typ"] == typ]
        if raenge:  # z. B. enthält der Holdout keine Fachfragen
            gesamt[typ] = kennzahlen(raenge)
    sekunden = sorted(e["sekunden"] for e in einzeln)
    return {"kennzahlen": gesamt, "fragen": einzeln, "sekunden_median": sekunden[len(sekunden) // 2]}


def lies_json(text: str) -> dict:
    """Holt das JSON-Objekt aus der Antwort des Prüfers, auch wenn Text drumherum steht."""
    try:
        return json.loads(text[text.find("{") : text.rfind("}") + 1])
    except ValueError:
        return {}


def pruefe(pruefer: Sprachmodell, frage: Frage, antwort: Antwort, einzelaussagen: bool = False) -> dict:
    """Lässt das Prüfer-Modell beurteilen, ob die Antwort korrekt und belegt ist."""
    nachricht = (
        f"Frage: {frage.frage}\n\nErwartete Kernaussage: {frage.kernaussage}\n\n"
        f"Gesetzesabschnitte:\n\n{formatiere_abschnitte(antwort.treffer)}\n\n"
        f"Antwort des Systems:\n{antwort.text}"
    )
    urteil = lies_json(pruefer.antworte(EINZELAUSSAGEN_PROMPT if einzelaussagen else PRUEFER_PROMPT, nachricht))
    ergebnis = {
        "korrekt": urteil.get("korrekt") if isinstance(urteil.get("korrekt"), bool) else None,
        "belegt": urteil.get("belegt") if isinstance(urteil.get("belegt"), bool) else None,
        "begruendung": str(urteil.get("begruendung", "")),
    }
    if einzelaussagen:
        aussagen = werte_aussagen_aus(urteil.get("aussagen"), antwort.treffer)
        ergebnis["aussagen"] = aussagen
        ergebnis["belegt"] = None if aussagen is None else all(a["belegt"] for a in aussagen)
    return ergebnis


def _ohne_leerraum(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def werte_aussagen_aus(aussagen, treffer: list) -> list[dict] | None:
    """Prüft die Liste des Prüfers auf die erwartete Form; None, wenn sie unbrauchbar ist.

    Zusätzlich wird nachgesehen, ob das Zitat des Prüfers wirklich in einem der Abschnitte steht
    (Leerraum und Groß-/Kleinschreibung egal). Das ist nur eine Information zum Nachlesen und
    ändert das Urteil nicht: Ein echtes Zitat beweist noch nicht, dass die Aussage daraus folgt.
    """
    if not isinstance(aussagen, list) or not all(
        isinstance(a, dict) and isinstance(a.get("belegt"), bool) for a in aussagen
    ):
        return None
    texte = [_ohne_leerraum(t.abschnitt.text) for t in treffer]
    ergebnis = []
    for a in aussagen:
        zitat = str(a.get("zitat", ""))
        ergebnis.append({
            "aussage": str(a.get("aussage", "")), "quelle": str(a.get("quelle", "")), "zitat": zitat,
            "belegt": a["belegt"],
            "zitat_gefunden": bool(_ohne_leerraum(zitat)) and any(_ohne_leerraum(zitat) in t for t in texte),
        })
    return ergebnis


def bewerte_antwort(frage: Frage, antwort: Antwort, urteil: dict) -> dict:
    """Automatische Prüfungen plus Urteil des Prüfers für eine Frage."""
    quellen = [t.abschnitt.quelle for t in antwort.treffer]
    gefunden = {p for q in quellen for p in paragraphen_in(q)}
    zitiert = zitierte_paragraphen(antwort.text)
    im_gesetz = bool(frage.paragraphen)
    return {
        "id": frage.id, "typ": frage.typ, "frage": frage.frage, "antwort": antwort.text,
        "gefunden": quellen,
        "suche_richtig": rang(frage, quellen) is not None if im_gesetz else None,
        "quelle_richtig": bool(zitiert & set(frage.paragraphen)) if im_gesetz else None,
        "nur_gefundene_zitiert": zitiert <= gefunden,
        **urteil,
        **({"entwurf": antwort.entwurf} if antwort.entwurf is not None else {}),
    }


ANTWORT_KENNZAHLEN = ("suche_richtig", "quelle_richtig", "nur_gefundene_zitiert", "korrekt", "belegt")


def anteil(eintraege: list[dict], feld: str) -> float | None:
    """Anteil der Einträge, bei denen `feld` wahr ist; Einträge ohne Wert zählen nicht mit."""
    werte = [e[feld] for e in eintraege if e.get(feld) is not None]
    return sum(werte) / len(werte) if werte else None


def kennzahlen_antworten(einzeln: list[dict]) -> dict[str, dict[str, float | None]]:
    gruppen = {"alle": einzeln}
    for typ in (*TYPEN, "ausserhalb"):
        gruppen[typ] = [e for e in einzeln if e["typ"] == typ]
    # Trennt Fehler der Suche von Fehlern des Sprachmodells:
    gruppen["suche ok"] = [e for e in einzeln if e.get("suche_richtig") is True]
    gruppen["suche daneben"] = [e for e in einzeln if e.get("suche_richtig") is False]
    return {name: {feld: anteil(e, feld) for feld in ANTWORT_KENNZAHLEN} for name, e in gruppen.items()}


def messe_antworten(fragen: list[Frage], suche: Suche, sprachmodell: Sprachmodell, pruefer: Sprachmodell,
                    system_prompt: str = SYSTEM_PROMPT, ganze_paragraphen: bool = False,
                    selbstpruefung: bool = False) -> dict:
    einzeln = []
    for frage in fragen:
        try:
            antwort = beantworte(frage.frage, suche, sprachmodell, system_prompt=system_prompt,
                                 ganze_paragraphen=ganze_paragraphen, selbstpruefung=selbstpruefung)
            eintrag = bewerte_antwort(frage, antwort, pruefe(pruefer, frage, antwort))
        except requests.RequestException as fehler:
            eintrag = {"id": frage.id, "typ": frage.typ, "frage": frage.frage, "fehler": str(fehler)}
        einzeln.append(eintrag)
        status = eintrag.get("fehler") or f"korrekt={eintrag['korrekt']} belegt={eintrag['belegt']}"
        print(f"[{frage.id:2}] {status}", flush=True)
    return {"kennzahlen": kennzahlen_antworten(einzeln), "fragen": einzeln}


def speichere(ergebnis: dict, art: str, einstellungen: dict) -> Path:
    """Legt das Ergebnis mit Zeitstempel in evaluation/ergebnisse/ ab."""
    ERGEBNIS_ORDNER.mkdir(parents=True, exist_ok=True)
    zeit = datetime.now()
    datei = ERGEBNIS_ORDNER / f"{art}_{zeit:%Y-%m-%d_%H%M%S}.json"
    inhalt = {"zeitpunkt": zeit.isoformat(timespec="seconds"), "einstellungen": einstellungen, **ergebnis}
    datei.write_text(json.dumps(inhalt, ensure_ascii=False, indent=2), encoding="utf-8")
    return datei


def zeige_kennzahlen(kennzahlen_je_gruppe: dict[str, dict[str, float]]):
    namen = list(next(iter(kennzahlen_je_gruppe.values())))
    spalten = [max(len(n), 4) + 2 for n in namen]
    print(f"{'':14}" + "".join(f"{n:>{breite}}" for n, breite in zip(namen, spalten)))
    for gruppe, werte in kennzahlen_je_gruppe.items():
        zellen = ("–" if werte[n] is None else f"{werte[n]:.2f}" for n in namen)
        print(f"{gruppe:14}" + "".join(f"{z:>{breite}}" for z, breite in zip(zellen, spalten)))


def _lade_suche(varianten: dict) -> Suche:
    """Baut die Suche mit den gewählten Bausteinen (Synonyme, Umformulieren, Beispielfragen)."""
    from rag_projekt.anreicherung import Umformulierer, lade_beispielfragen
    from rag_projekt.llm import lade_sprachmodell
    from rag_projekt.loader.gesetz import lade_alle_quellen, lade_mietrecht
    from rag_projekt.zerlegen import zerlege

    umformulierer = None
    if varianten["umformulieren"]:
        umformulierer = Umformulierer(lade_sprachmodell(), UMFORMULIER_ORDNER)
    beispielfragen = lade_beispielfragen() if varianten["beispielfragen"] else None
    dokumente = lade_alle_quellen() if varianten["quellen"] == "alle" else lade_mietrecht()
    return Suche(zerlege(dokumente), synonyme=varianten["synonyme"],
                 umformulierer=umformulierer, beispielfragen=beispielfragen,
                 reranker=RERANKER if varianten["reranker"] else None,
                 stichwortsuche=varianten["stichwortsuche"], gliederung=varianten["gliederung"])


def _art(art: str, fragen_datei: Path) -> str:
    """Ergebnisse anderer Fragenkataloge bekommen den Dateinamen als Zusatz, z. B. "suche_holdout"."""
    return art if fragen_datei == FRAGEN_DATEI else f"{art}_{fragen_datei.stem}"


def fasse_zusammen(laeufe: list[dict]) -> tuple[dict, dict]:
    """Mittelwert und Spannweite (kleinster, größter Wert) jeder Kennzahl über mehrere Läufe."""
    mittel, spannweite = {}, {}
    for gruppe, werte in laeufe[0]["kennzahlen"].items():
        mittel[gruppe], spannweite[gruppe] = {}, {}
        for name in werte:
            alle = [lauf["kennzahlen"][gruppe][name] for lauf in laeufe]
            mittel[gruppe][name] = sum(alle) / len(alle)
            spannweite[gruppe][name] = [min(alle), max(alle)]
    return mittel, spannweite


def zeige_spannweite(mittel: dict, spannweite: dict):
    namen = list(next(iter(mittel.values())))
    print(f"{'':14}" + "".join(f"{n:>18}" for n in namen))
    for gruppe in mittel:
        zellen = (f"{mittel[gruppe][n]:.2f} ({spannweite[gruppe][n][0]:.2f}–{spannweite[gruppe][n][1]:.2f})"
                  for n in namen)
        print(f"{gruppe:14}" + "".join(f"{z:>18}" for z in zellen))


def main_suche(varianten: dict, fragen_datei: Path, wiederholungen: int):
    from rag_projekt.zerlegen import MAX_WOERTER

    suche, fragen = _lade_suche(varianten), lade_fragen(fragen_datei)
    laeufe = []
    for nummer in range(1, wiederholungen + 1):
        if wiederholungen > 1:
            print(f"Lauf {nummer}/{wiederholungen} ...", flush=True)
        if suche.umformulierer:
            suche.umformulierer.lauf = nummer
        laeufe.append(messe_suche(suche, fragen))

    print("\nNicht unter den ersten 5" + (f" (Anteil der {wiederholungen} Läufe):" if wiederholungen > 1 else ":"))
    for i, e in enumerate(laeufe[0]["fragen"]):
        raenge = [lauf["fragen"][i]["rang"] for lauf in laeufe]
        verfehlt = sum(r is None or r > 5 for r in raenge)
        if verfehlt:
            plaetze = ", ".join(f"Platz {r}" if r else f"nicht unter {SUCHTIEFE}" for r in raenge)
            print(f"  [{e['id']:2}] {e['frage']}  → {', '.join(e['erwartet'])}: {plaetze}")
    print()

    einstellungen = {"modell": MODELL, "max_woerter": MAX_WOERTER, **varianten, "fragen": fragen_datei.name,
                     "wiederholungen": wiederholungen}
    if wiederholungen == 1:
        ergebnis = laeufe[0]
        zeige_kennzahlen(ergebnis["kennzahlen"])
        print(f"\nSuchzeit je Frage (Median): {ergebnis['sekunden_median']:.2f} s")
    else:
        mittel, spannweite = fasse_zusammen(laeufe)
        ergebnis = {"kennzahlen": mittel, "spannweite": spannweite, "laeufe": laeufe}
        zeige_spannweite(mittel, spannweite)
    datei = speichere(ergebnis, _art("suche", fragen_datei), einstellungen)
    print(f"\nGespeichert: {datei.relative_to(EVALUATION_ORDNER.parent)}")


def main_naehe(varianten: dict, fragen_datei: Path):
    """Speichert je Frage die besten Kosinus-Werte, getrennt nach beantwortbar und außerhalb."""
    werte = messe_naehe(_lade_suche(varianten), lade_fragen(fragen_datei))
    for e in sorted(werte, key=lambda e: e["text"]):
        bf = f"{e['beispielfrage']:.3f}" if "beispielfrage" in e else "–"
        print(f"  [{e['id']:3}] {e['typ']:10} Text {e['text']:.3f}  Beispielfrage {bf}  {e['frage'][:60]}")
    einstellungen = {"modell": MODELL, **varianten, "fragen": fragen_datei.name}
    datei = speichere({"fragen": werte}, _art("naehe", fragen_datei), einstellungen)
    print(f"\nGespeichert: {datei.relative_to(EVALUATION_ORDNER.parent)}")


def main_antworten(anzahl: int | None, varianten: dict, fragen_datei: Path):
    from rag_projekt.llm import lade_sprachmodell
    from rag_projekt.zerlegen import MAX_WOERTER

    sprachmodell, pruefer = lade_sprachmodell(), lade_sprachmodell(pruefer=True)
    fragen = lade_fragen(fragen_datei)[:anzahl]
    system_prompt = PROMPTS[varianten["prompt"]]
    ergebnis = messe_antworten(fragen, _lade_suche(varianten), sprachmodell, pruefer, system_prompt,
                               varianten["ganze_paragraphen"], varianten["selbstpruefung"])

    print("\nNicht korrekt oder nicht belegt (Begründung des Prüfers):")
    for e in ergebnis["fragen"]:
        if e.get("korrekt") is not True or e.get("belegt") is not True:
            print(f"  [{e['id']:2}] korrekt={e.get('korrekt')} belegt={e.get('belegt')}: "
                  f"{e.get('begruendung') or e.get('fehler')}")
    print()
    zeige_kennzahlen(ergebnis["kennzahlen"])

    einstellungen = {"modell": MODELL, "max_woerter": MAX_WOERTER, **varianten, "fragen": fragen_datei.name,
                     "sprachmodell": sprachmodell.modell, "pruefer": pruefer.modell,
                     "system_prompt": system_prompt, "anzahl_fragen": len(fragen),
                     **({"selbstpruefung_zusatz": SELBSTPRUEFUNG} if varianten["selbstpruefung"] else {})}
    datei = speichere(ergebnis, _art("antworten", fragen_datei), einstellungen)
    print(f"\nGespeichert: {datei.relative_to(EVALUATION_ORDNER.parent)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Misst Suche oder Antworten am Fragenkatalog.")
    parser.add_argument("art", choices=["suche", "antworten", "naehe"])
    parser.add_argument("--anzahl", type=int, help="nur die ersten N Fragen (für einen kurzen Probelauf)")
    parser.add_argument("--fragen", type=Path, default=FRAGEN_DATEI, help="anderer Fragenkatalog (JSON)")
    parser.add_argument("--synonyme", choices=SYNONYM_MODI, help="Synonymliste einschalten")
    parser.add_argument("--umformulieren", action="store_true", help="Frage vom Sprachmodell umformulieren lassen")
    parser.add_argument("--beispielfragen", action="store_true", help="Beispielfragen je Abschnitt mit durchsuchen")
    parser.add_argument("--stichwortsuche", action="store_true", help="BM25 als weitere Rangliste (RRF)")
    parser.add_argument("--gliederung", action="store_true", help="Gliederung des Gesetzes mit einbetten")
    parser.add_argument("--reranker", action="store_true", help=f"Top {KANDIDATEN} mit {RERANKER} neu sortieren")
    parser.add_argument("--prompt", choices=list(PROMPTS), default="standard",
                        help="nur antworten: streng = erst prüfen, ob ein Abschnitt genau den Fall regelt")
    parser.add_argument("--ganze-paragraphen", action="store_true",
                        help="nur antworten: zu jedem Teil eines geteilten Paragraphen alle Teile mitgeben")
    parser.add_argument("--selbstpruefung", action="store_true",
                        help="nur antworten: Entwurf in einer zweiten Anfrage am Gesetzestext prüfen lassen")
    parser.add_argument("--quellen", choices=QUELLEN, default="bgb",
                        help="bgb: nur BGB-Mietrecht (Standard, wie alle bisherigen Messungen); alle: BGB + BetrKV")
    parser.add_argument("--wiederholungen", type=int, default=1, help="nur suche: N Läufe, Mittelwert und Spannweite")
    argumente = parser.parse_args()
    fragen_datei = argumente.fragen.resolve()
    varianten = {"synonyme": argumente.synonyme, "umformulieren": argumente.umformulieren,
                 "beispielfragen": argumente.beispielfragen, "reranker": argumente.reranker,
                 "quellen": argumente.quellen, "stichwortsuche": argumente.stichwortsuche,
                 "gliederung": argumente.gliederung, "prompt": argumente.prompt,
                 "ganze_paragraphen": argumente.ganze_paragraphen, "selbstpruefung": argumente.selbstpruefung}
    if argumente.art == "suche":
        main_suche(varianten, fragen_datei, argumente.wiederholungen)
    elif argumente.art == "naehe":
        main_naehe(varianten, fragen_datei)
    else:
        main_antworten(argumente.anzahl, varianten, fragen_datei)
