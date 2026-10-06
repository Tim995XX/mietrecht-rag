"""Abgleich des Prüfer-Modells mit einer Referenz-Bewertung (Mensch oder sorgfältige Einzelprüfung).

1. python -m rag_projekt.abgleich erstellen
   → erzeugt evaluation/abgleich.html mit zufällig ausgewählten Antworten zum Bewerten
2. Im Browser bewerten und "abgleich.json" herunterladen
3. python -m rag_projekt.abgleich auswerten <pfad/zu/abgleich.json>
   → wie oft stimmt der Prüfer mit dieser Referenz-Bewertung überein?
4. python -m rag_projekt.abgleich nachpruefen <pfad/zu/abgleich.json> [N]
   → bewertet dieselben Antworten N-mal (Standard 3) neu, abwechselnd mit dem bisherigen Prüfer
     und dem Prüfer mit Einzelaussagen, und vergleicht beide mit der Referenz
"""

import html
import json
import random
import sys
from pathlib import Path

import requests

from rag_projekt.antwort import Antwort
from rag_projekt.evaluation import ERGEBNIS_ORDNER, EVALUATION_ORDNER, lade_fragen, pruefe, speichere
from rag_projekt.loader.gesetz import lade_mietrecht
from rag_projekt.suche import Treffer
from rag_projekt.zerlegen import zerlege

ANZAHL = 12
STARTWERT = 42  # fester Startwert: dieselbe Auswahl bei jedem Aufruf
SEITE = EVALUATION_ORDNER / "abgleich.html"
MERKMALE = ("korrekt", "belegt")
PRUEFER_VARIANTEN = {"bisher": False, "einzelaussagen": True}  # Wert = pruefe(einzelaussagen=...)


def neuester_lauf() -> Path:
    return max(ERGEBNIS_ORDNER.glob("antworten_*.json"))


def waehle_aus(eintraege: list[dict], anzahl: int = ANZAHL, startwert: int = STARTWERT) -> list[dict]:
    """Zufällige, aber wiederholbare Auswahl; Einträge mit Fehler sind nicht bewertbar."""
    bewertbar = [e for e in eintraege if "fehler" not in e]
    auswahl = random.Random(startwert).sample(bewertbar, min(anzahl, len(bewertbar)))
    return sorted(auswahl, key=lambda e: e["id"])


def _karte(nummer: int, eintrag: dict, kernaussage: str, texte: dict[str, str]) -> str:
    e = html.escape
    abschnitte = "".join(
        f"<h4>{e(quelle)}</h4><p>{e(texte.get(quelle, '(Text nicht gefunden)'))}</p>"
        for quelle in eintrag["gefunden"]
    )
    auswahl = "".join(
        f"""<fieldset><legend>{merkmal}</legend>
          <label><input type="radio" name="{eintrag['id']}-{merkmal}" value="true"> ja</label>
          <label><input type="radio" name="{eintrag['id']}-{merkmal}" value="false"> nein</label>
        </fieldset>"""
        for merkmal in MERKMALE
    )
    return f"""
    <section class="karte" data-id="{eintrag['id']}">
      <p class="nummer">{nummer} von {{GESAMT}} · Frage {eintrag['id']}</p>
      <h2>{e(eintrag['frage'])}</h2>
      <p class="kern"><strong>Erwartete Kernaussage:</strong> {e(kernaussage)}</p>
      <div class="antwort">{e(eintrag['antwort'])}</div>
      <details><summary>Gesetzesabschnitte, die dem Modell vorlagen</summary>{abschnitte}</details>
      <div class="bewertung">{auswahl}
        <label class="notiz">Notiz (optional) <input type="text" name="{eintrag['id']}-notiz"></label>
      </div>
    </section>"""


def erstelle_seite(lauf: Path) -> Path:
    daten = json.loads(lauf.read_text(encoding="utf-8"))
    kernaussagen = {f.id: f.kernaussage for f in lade_fragen()}
    texte = {a.quelle: a.text for a in zerlege(lade_mietrecht())}
    auswahl = waehle_aus(daten["fragen"])

    karten = "".join(
        _karte(i, e, kernaussagen[e["id"]], texte) for i, e in enumerate(auswahl, start=1)
    ).replace("{GESAMT}", str(len(auswahl)))
    seite = VORLAGE.replace("{KARTEN}", karten).replace("{LAUF}", html.escape(lauf.name))
    SEITE.write_text(seite, encoding="utf-8")
    return SEITE


def auswerten(bewertung_datei: Path, lauf: Path | None = None) -> dict:
    """Vergleicht die Referenz-Bewertung mit dem Prüfer-Urteil aus demselben Lauf."""
    bewertung = json.loads(bewertung_datei.read_text(encoding="utf-8"))
    lauf = lauf or ERGEBNIS_ORDNER / bewertung["lauf"]
    pruefer = {e["id"]: e for e in json.loads(lauf.read_text(encoding="utf-8"))["fragen"]}
    return vergleiche(bewertung["bewertungen"], pruefer)


def vergleiche(bewertungen: list[dict], pruefer: dict[int, dict]) -> dict:
    """Übereinstimmung zwischen Referenz-Bewertungen und Prüfer-Urteilen (je Antwort-ID)."""
    ergebnis = {}
    for merkmal in MERKMALE:
        # Nur Antworten, zu denen sowohl Referenz als auch Prüfer ein Urteil abgegeben haben.
        beide = [
            (b, pruefer[b["id"]])
            for b in bewertungen
            if b.get(merkmal) is not None and pruefer[b["id"]].get(merkmal) is not None
        ]
        uneinig = [
            {"id": b["id"], "referenz": b[merkmal], "pruefer": p[merkmal],
             "notiz": b.get("notiz", ""), "begruendung_pruefer": p.get("begruendung", "")}
            for b, p in beide
            if b[merkmal] != p[merkmal]
        ]
        ergebnis[merkmal] = {
            "bewertet": len(beide),
            "uebereinstimmung": 1 - len(uneinig) / len(beide) if beide else None,
            "referenz_ja": sum(b[merkmal] for b, _ in beide),
            "pruefer_ja": sum(p[merkmal] for _, p in beide),
            "uneinig": uneinig,
        }
    return ergebnis


def nachpruefen(bewertung_datei: Path, wiederholungen: int = 3) -> dict:
    """Lässt die Antworten aus dem Lauf der Referenz-Bewertung erneut prüfen, je Variante N-mal.

    Die Varianten wechseln sich ab (bisher, einzelaussagen, bisher, ...), damit Schwankungen des
    Anbieters im Laufe des Tages beide gleich treffen. Die Gesetzesabschnitte werden anhand ihrer
    Quelle ("BGB § 573c") wiederhergestellt; der Lauf speichert nur die Quellen, nicht die Texte.
    """
    from rag_projekt.llm import lade_sprachmodell

    bewertung = json.loads(bewertung_datei.read_text(encoding="utf-8"))
    lauf = json.loads((ERGEBNIS_ORDNER / bewertung["lauf"]).read_text(encoding="utf-8"))
    eintraege = {e["id"]: e for e in lauf["fragen"]}
    fragen = {f.id: f for f in lade_fragen()}
    abschnitte = {a.quelle: a for a in zerlege(lade_mietrecht())}
    pruefer = lade_sprachmodell(pruefer=True)

    laeufe = []
    for nummer in range(1, wiederholungen + 1):
        for variante, einzelaussagen in PRUEFER_VARIANTEN.items():
            print(f"Lauf {nummer}/{wiederholungen}, Prüfer {variante} ...", flush=True)
            urteile = {}
            for b in bewertung["bewertungen"]:
                e = eintraege[b["id"]]
                antwort = Antwort(e["antwort"], [Treffer(abschnitte[q], 0.0) for q in e["gefunden"]])
                try:
                    urteile[b["id"]] = pruefe(pruefer, fragen[b["id"]], antwort, einzelaussagen)
                except requests.RequestException as fehler:
                    urteile[b["id"]] = {"korrekt": None, "belegt": None, "fehler": str(fehler)}
                u = urteile[b["id"]]
                print(f"  [{b['id']:2}] korrekt={u['korrekt']} belegt={u['belegt']}", flush=True)
            laeufe.append({"nummer": nummer, "variante": variante, "urteile": urteile,
                           "vergleich": vergleiche(bewertung["bewertungen"], urteile)})
    return {"referenz": bewertung_datei.name, "lauf": bewertung["lauf"], "pruefer": pruefer.modell,
            "laeufe": laeufe}


def main():
    if sys.argv[1:2] == ["erstellen"]:
        lauf = neuester_lauf()
        print(f"Seite erstellt aus {lauf.name}: {erstelle_seite(lauf)}")
    elif sys.argv[1:2] == ["auswerten"] and len(sys.argv) == 3:
        datei = Path(sys.argv[2])
        bewerter = json.loads(datei.read_text(encoding="utf-8")).get("bewerter", "Mensch")
        print(f"Referenz-Bewertung von: {bewerter}")
        for merkmal, werte in auswerten(datei).items():
            quote = werte["uebereinstimmung"]
            print(f"\n{merkmal}: Übereinstimmung {quote:.0%} bei {werte['bewertet']} Antworten "
                  f"(Referenz sagt ja: {werte['referenz_ja']}, Prüfer sagt ja: {werte['pruefer_ja']})")
            for u in werte["uneinig"]:
                print(f"  [{u['id']:2}] Referenz={u['referenz']} Prüfer={u['pruefer']}")
                if u["notiz"]:
                    print(f"       Notiz: {u['notiz']}")
                print(f"       Prüfer: {u['begruendung_pruefer']}")
    elif sys.argv[1:2] == ["nachpruefen"] and len(sys.argv) in (3, 4):
        datei = Path(sys.argv[2])
        ergebnis = nachpruefen(datei, int(sys.argv[3]) if len(sys.argv) == 4 else 3)
        print(f"\nReferenz: {datei.name}")
        for l in ergebnis["laeufe"]:
            werte = l["vergleich"]
            nicht_belegt = sorted(i for i, u in l["urteile"].items() if u["belegt"] is False)
            ohne_urteil = sorted(i for i, u in l["urteile"].items() if u["belegt"] is None)
            print(f"  Lauf {l['nummer']} {l['variante']:15} korrekt {werte['korrekt']['uebereinstimmung']:.0%}  "
                  f"belegt {werte['belegt']['uebereinstimmung']:.0%}  nicht belegt: {nicht_belegt}"
                  + (f"  ohne Urteil: {ohne_urteil}" if ohne_urteil else ""))
        gespeichert = speichere(ergebnis, "pruefer_abgleich", {"wiederholungen": len(ergebnis["laeufe"]) // 2})
        print(f"\nGespeichert: {gespeichert.relative_to(EVALUATION_ORDNER.parent)}")
    else:
        sys.exit(__doc__)


VORLAGE = """<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prüfer-Abgleich</title>
<style>
  :root { --grund: #f7f6f3; --karte: #ffffff; --text: #1f1f1f; --leise: #666; --rand: #ddd;
          --akzent: #2f5d8a; --antwort: #eef3f8; }
  @media (prefers-color-scheme: dark) {
    :root { --grund: #161616; --karte: #202020; --text: #e8e8e8; --leise: #a0a0a0; --rand: #3a3a3a;
            --akzent: #8db4dc; --antwort: #1d2733; }
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--grund); color: var(--text);
         font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; }
  main { max-width: 760px; margin: 0 auto; padding: 24px 16px 96px; }
  h1 { font-size: 1.5rem; margin: 0 0 8px; }
  .einleitung { color: var(--leise); }
  .einleitung dt { font-weight: 600; color: var(--text); }
  .karte { background: var(--karte); border: 1px solid var(--rand); border-radius: 10px;
           padding: 20px; margin: 20px 0; }
  .nummer { color: var(--leise); font-size: .85rem; margin: 0; }
  h2 { font-size: 1.15rem; margin: 4px 0 12px; }
  .kern { margin: 0 0 12px; }
  .antwort { background: var(--antwort); border-radius: 8px; padding: 12px 14px; white-space: pre-wrap; }
  details { margin: 12px 0; }
  summary { cursor: pointer; color: var(--akzent); }
  details h4 { margin: 12px 0 2px; font-size: .9rem; }
  details p { margin: 0; white-space: pre-wrap; font-size: .9rem; color: var(--leise); }
  .bewertung { display: flex; flex-wrap: wrap; gap: 12px 24px; align-items: end; margin-top: 12px; }
  fieldset { border: 0; padding: 0; margin: 0; }
  legend { font-weight: 600; }
  fieldset label { margin-right: 12px; cursor: pointer; }
  .notiz { flex: 1 1 220px; font-size: .9rem; color: var(--leise); }
  .notiz input { display: block; width: 100%; margin-top: 4px; padding: 6px 8px; font: inherit;
                 color: var(--text); background: var(--grund); border: 1px solid var(--rand); border-radius: 6px; }
  .leiste { position: fixed; bottom: 0; left: 0; right: 0; background: var(--karte);
            border-top: 1px solid var(--rand); padding: 12px 16px; }
  .leiste div { max-width: 760px; margin: 0 auto; display: flex; gap: 16px; align-items: center;
                justify-content: space-between; flex-wrap: wrap; }
  button { font: inherit; padding: 8px 16px; border: 0; border-radius: 6px; cursor: pointer;
           background: var(--akzent); color: var(--grund); }
</style>
</head>
<body>
<main>
  <h1>Prüfer-Abgleich</h1>
  <div class="einleitung">
    <p>Zufällig ausgewählte Antworten aus dem Lauf <code>{LAUF}</code>. Das Urteil des Prüfer-Modells
       ist absichtlich ausgeblendet.</p>
    <dl>
      <dt>korrekt</dt><dd>Enthält die Antwort die erwartete Kernaussage sinngemäß, ohne ihr zu widersprechen?</dd>
      <dt>belegt</dt><dd>Steht jede rechtliche Aussage der Antwort auch in den Gesetzesabschnitten?
        Stimmt eine Aussage, steht aber nicht in den Abschnitten, ist sie nicht belegt.
        „Nichts gefunden“ gilt als belegt.</dd>
    </dl>
  </div>
  {KARTEN}
</main>
<div class="leiste"><div>
  <span id="stand"></span>
  <button id="herunterladen">abgleich.json herunterladen</button>
</div></div>
<script>
  const SPEICHER = "pruefer-abgleich:{LAUF}";
  const felder = () => document.querySelectorAll("input");

  function sammle() {
    return [...document.querySelectorAll(".karte")].map(karte => {
      const id = Number(karte.dataset.id);
      const wert = name => {
        const feld = karte.querySelector(`input[name="${id}-${name}"]:checked`);
        return feld ? feld.value === "true" : null;
      };
      return { id, korrekt: wert("korrekt"), belegt: wert("belegt"),
               notiz: karte.querySelector(`input[name="${id}-notiz"]`).value };
    });
  }

  function aktualisiere() {
    const bewertungen = sammle();
    const fertig = bewertungen.filter(b => b.korrekt !== null && b.belegt !== null).length;
    document.getElementById("stand").textContent = `${fertig} von ${bewertungen.length} bewertet`;
    try { localStorage.setItem(SPEICHER, JSON.stringify(bewertungen)); } catch (e) {}
  }

  try {
    for (const b of JSON.parse(localStorage.getItem(SPEICHER)) || []) {
      for (const merkmal of ["korrekt", "belegt"]) {
        if (b[merkmal] === null) continue;
        const feld = document.querySelector(`input[name="${b.id}-${merkmal}"][value="${b[merkmal]}"]`);
        if (feld) feld.checked = true;
      }
      const notiz = document.querySelector(`input[name="${b.id}-notiz"]`);
      if (notiz) notiz.value = b.notiz || "";
    }
  } catch (e) {}

  felder().forEach(feld => feld.addEventListener("input", aktualisiere));
  aktualisiere();

  document.getElementById("herunterladen").addEventListener("click", () => {
    const daten = { lauf: "{LAUF}", bewertungen: sammle() };
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(daten, null, 2)], { type: "application/json" }));
    link.download = "abgleich.json";
    link.click();
  });
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
