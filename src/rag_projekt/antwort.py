"""Der eigentliche RAG-Schritt: passende Abschnitte suchen und daraus eine Antwort erzeugen."""

import re
from collections import defaultdict
from dataclasses import dataclass

from rag_projekt.dokument import Dokument
from rag_projekt.llm import Sprachmodell
from rag_projekt.suche import Suche, Treffer

SYSTEM_PROMPT = """Du beantwortest Fragen zum deutschen Mietrecht.

Zu jeder Frage bekommst du Gesetzesabschnitte, die eine automatische Suche gefunden hat.
Die Person, die fragt, kennt diese Abschnitte nicht und hat sie nicht selbst geschickt.

Regeln:
- Antworte ausschließlich auf Grundlage dieser Gesetzesabschnitte, nicht aus eigenem Wissen.
- Nenne keine Paragraphen, die nicht unter den Abschnitten stehen.
- Prüfe bei jedem Abschnitt, ob seine Voraussetzungen auf den Fall in der Frage zutreffen.
  Verwende ihn nur dann, und übertrage eine Regel nicht auf Fälle, die der Abschnitt nicht regelt.
- Setze die Quelle direkt hinter die Aussage, die sie belegt, in eckigen Klammern und genau so
  geschrieben wie über dem Abschnitt, also mit Gesetz, Paragraph und ggf. Absatz,
  z. B. "Aussage A [BGB § 100 Abs. 2]. Aussage B [BGB § 101]."
- Wenn die Abschnitte die Frage nicht beantworten, sage in einem Satz, dass du in den gefundenen
  Gesetzesabschnitten nichts dazu gefunden hast. Rate nicht.
- Antworte auf Deutsch, in wenigen Sätzen und so, dass Laien es verstehen."""

# Variante "streng" (PLAN.md, Etappe 4, "Nichts gefunden" Stufe 2): Statt der weichen Regel
# "Wenn die Abschnitte die Frage nicht beantworten ..." muss das Modell zuerst prüfen, ob ein
# Abschnitt genau diesen Fall regelt. Anlass sind Holdout 104 (leitet aus § 556a eine Regel zur
# Heizkostenverteilung ab) und 130 (überträgt § 541 auf einen Nachbarn).
NICHTS_GEFUNDEN = "In den gefundenen Gesetzesabschnitten habe ich dazu nichts gefunden."
STRENGER_PROMPT = SYSTEM_PROMPT.replace(
    """- Wenn die Abschnitte die Frage nicht beantworten, sage in einem Satz, dass du in den gefundenen
  Gesetzesabschnitten nichts dazu gefunden hast. Rate nicht.""",
    f"""- Prüfe vor dem Antworten, ob mindestens ein Abschnitt genau den Fall in der Frage regelt:
  dieselben Beteiligten (z. B. Mieter und Vermieter, nicht Nachbarn oder Behörden) und denselben
  Gegenstand. Dass ein Abschnitt nur dasselbe Oberthema hat (z. B. Betriebskosten, Kündigung),
  reicht nicht.
- Regelt keiner der Abschnitte den Fall, antworte nur mit diesem Satz: "{NICHTS_GEFUNDEN}"
  Leite dann nichts aus verwandten Abschnitten ab und gib keine allgemeinen Ratschläge.""",
)
assert STRENGER_PROMPT != SYSTEM_PROMPT
PROMPTS = {"standard": SYSTEM_PROMPT, "streng": STRENGER_PROMPT}


# "§ 558", "§558", "§ 558 Abs. 1" (auch mit schmalen Leerzeichen wie U+202F) → "§ 558"
PARAGRAPH = re.compile(r"§\s*(\d+[a-z]?)")
# Als Zitat zählt nur, was in eckigen Klammern steht, wie im Prompt verlangt. Verweise im
# Fließtext ("Entschädigung nach § 546a", "§ 721 ZPO") sind keine Quellenangaben.
ZITAT = re.compile(r"\[([^\]]*)\]")
# Absatz oder Nummer in einem Zitat: "Abs. 3", "Abs.\u202f3", "(1)", "Nr. 14"
ZITAT_ABSATZ = re.compile(r"(?:Abs\.\s*|\()(\d+[a-z]?)")
ZITAT_NUMMER = re.compile(r"Nr\.\s*(\d+)")
# Absätze und Nummern am Zeilenanfang eines Abschnitts: "(3a) ...", "14. die Kosten ..."
TEXT_ABSATZ = re.compile(r"^\((\d+[a-z]?)\) ", re.MULTILINE)
TEXT_NUMMER = re.compile(r"^(\d+)\. ", re.MULTILINE)

HINWEIS = "Hinweis: Automatisch erzeugte Antwort, keine Rechtsberatung."

# Unsichtbare Zeichen, die manche Sprachmodelle einstreuen, z. B. in "[\u200bBGB § 536]".
UNSICHTBARE_ZEICHEN = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))


@dataclass
class Antwort:
    text: str
    treffer: list[Treffer]  # die Abschnitte, die das Sprachmodell zu sehen bekam
    entwurf: str | None = None  # erste Antwort vor der Selbstprüfung (nur mit selbstpruefung=True)


def paragraphen_in(text: str) -> list[str]:
    """Alle Paragraphen, die in einem Text genannt werden, einheitlich geschrieben."""
    return [f"§ {nummer}" for nummer in PARAGRAPH.findall(text)]


def zitierte_paragraphen(antwort: str) -> set[str]:
    """Die Paragraphen, die eine Antwort in eckigen Klammern als Quelle angibt."""
    return {p for zitat in ZITAT.findall(antwort) for p in paragraphen_in(zitat)}


def ist_zitiert(abschnitt: Dokument, antwort: str) -> bool:
    """Gibt die Antwort diesen Abschnitt als Quelle an?

    Sprachmodelle zitieren uneinheitlich ("[BGB § 556 Abs. 3]", "[§\u202f556 Abs.\u202f3 BGB]",
    "[§ 536c (1)]"), deshalb kein exakter Textvergleich: Der Paragraph muss stimmen, und nennt
    das Zitat Absätze oder Nummern, muss mindestens einer davon im Abschnitt stehen.
    """
    paragraphen = set(paragraphen_in(abschnitt.quelle))
    for zitat in ZITAT.findall(antwort):
        if not paragraphen & set(paragraphen_in(zitat)):
            continue
        for im_zitat, im_text in ((ZITAT_ABSATZ, TEXT_ABSATZ), (ZITAT_NUMMER, TEXT_NUMMER)):
            genannt, vorhanden = set(im_zitat.findall(zitat)), set(im_text.findall(abschnitt.text))
            if genannt and vorhanden and not genannt & vorhanden:
                break
        else:
            return True
    return False


def formatiere_abschnitte(treffer: list[Treffer]) -> str:
    """Die gefundenen Abschnitte als Text, jeder mit seiner Quelle in eckigen Klammern."""
    return "\n\n".join(
        f"[{t.abschnitt.quelle}] {t.abschnitt.titel}\n{t.abschnitt.text}" for t in treffer
    )


# "BGB § 559 Abs. 3a" → "BGB § 559". Nur nach Absätzen geteilte Paragraphen: Absätze bauen
# aufeinander auf (Abs. 1 enthält meist die Grundregel). Die Nummern von BetrKV § 2 sind
# eigenständige Kostenposten und zusammen über 1.100 Wörter lang; sie bleiben einzeln.
ABSATZ_TEIL = re.compile(r"^(.+?) Abs\. ")


def ergaenze_paragraphen(treffer: list[Treffer], abschnitte: list[Dokument]) -> list[Treffer]:
    """Ersetzt jeden Teil eines geteilten Paragraphen durch alle Teile dieses Paragraphen.

    Anlass (PLAN.md, Etappe 4, Idee A): Bei der Frage nach der Mieterhöhung nach einer
    Modernisierung fand die Suche nur § 559 Abs. 3a (Obergrenzen); die Grundregel "8 Prozent
    der Kosten" steht in Abs. 1 und fehlte dem Sprachmodell. Die Teile kommen in
    Gesetzesreihenfolge an die Stelle des ersten gefundenen Teils; weitere gefundene Teile
    desselben Paragraphen fallen weg, weil sie schon enthalten sind.
    """
    teile = defaultdict(list)
    for abschnitt in abschnitte:
        if passend := ABSATZ_TEIL.match(abschnitt.quelle):
            teile[passend.group(1)].append(abschnitt)

    ergebnis, schon_drin = [], set()
    for t in treffer:
        passend = ABSATZ_TEIL.match(t.abschnitt.quelle)
        if not passend:
            ergebnis.append(t)
        elif passend.group(1) not in schon_drin:
            schon_drin.add(passend.group(1))
            ergebnis += [Treffer(a, t.aehnlichkeit) for a in teile[passend.group(1)]]
    return ergebnis


def baue_nachricht(frage: str, treffer: list[Treffer]) -> str:
    """Setzt die gefundenen Abschnitte und die Frage zu einer Nachricht zusammen."""
    return f"Gesetzesabschnitte:\n\n{formatiere_abschnitte(treffer)}\n\nFrage: {frage}"


# Selbstprüfung (PLAN.md, Etappe 4, Idee C): Eine zweite Anfrage prüft den Entwurf am
# Gesetzestext. Anlass sind Antworten, die eine Ausnahme weglassen (Schonfrist bei der
# Kündigung wegen Mietrückstand) oder "nichts gefunden" sagen, obwohl der Abschnitt vorlag.
# Wird an den jeweiligen System-Prompt angehängt, damit dieselben Regeln gelten.
SELBSTPRUEFUNG = """

Diesmal bekommst du zusätzlich einen Entwurf für die Antwort. Prüfe ihn, bevor du antwortest:
1. Steht jede Aussage des Entwurfs so in den Gesetzesabschnitten, und passt sie auf den Fall
   in der Frage? Streiche oder berichtige Aussagen, bei denen das nicht so ist.
2. Gibt es in den verwendeten Abschnitten Ausnahmen, Voraussetzungen, Fristen oder Grenzen,
   die für den Fall in der Frage wichtig sind, aber im Entwurf fehlen? Ergänze sie.
3. Sagt der Entwurf, dass nichts gefunden wurde: Regelt wirklich keiner der Abschnitte den Fall?
Gib danach nur die endgültige Antwort aus, ohne Vorbemerkung und ohne deine Prüfung zu
beschreiben. Ist nichts zu verbessern, gib den Entwurf unverändert aus."""


def baue_pruefnachricht(frage: str, treffer: list[Treffer], entwurf: str) -> str:
    return f"{baue_nachricht(frage, treffer)}\n\nEntwurf:\n{entwurf}"


def beantworte(
    frage: str, suche: Suche, sprachmodell: Sprachmodell, anzahl: int = 5, system_prompt: str = SYSTEM_PROMPT,
    ganze_paragraphen: bool = False, selbstpruefung: bool = False,
) -> Antwort:
    treffer = suche.suche(frage, anzahl)
    if ganze_paragraphen:
        treffer = ergaenze_paragraphen(treffer, suche.abschnitte)
    text = sprachmodell.antworte(system_prompt, baue_nachricht(frage, treffer)).translate(UNSICHTBARE_ZEICHEN)
    if not selbstpruefung:
        return Antwort(text=text, treffer=treffer)
    geprueft = sprachmodell.antworte(system_prompt + SELBSTPRUEFUNG, baue_pruefnachricht(frage, treffer, text))
    return Antwort(text=geprueft.translate(UNSICHTBARE_ZEICHEN), treffer=treffer, entwurf=text)
