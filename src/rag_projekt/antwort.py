"""Der eigentliche RAG-Schritt: passende Abschnitte suchen und daraus eine Antwort erzeugen."""

from dataclasses import dataclass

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


# Unsichtbare Zeichen, die manche Sprachmodelle einstreuen, z. B. in "[\u200bBGB § 536]".
UNSICHTBARE_ZEICHEN = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))


@dataclass
class Antwort:
    text: str
    treffer: list[Treffer]  # die Abschnitte, die das Sprachmodell zu sehen bekam


def formatiere_abschnitte(treffer: list[Treffer]) -> str:
    """Die gefundenen Abschnitte als Text, jeder mit seiner Quelle in eckigen Klammern."""
    return "\n\n".join(
        f"[{t.abschnitt.quelle}] {t.abschnitt.titel}\n{t.abschnitt.text}" for t in treffer
    )


def baue_nachricht(frage: str, treffer: list[Treffer]) -> str:
    """Setzt die gefundenen Abschnitte und die Frage zu einer Nachricht zusammen."""
    return f"Gesetzesabschnitte:\n\n{formatiere_abschnitte(treffer)}\n\nFrage: {frage}"


def beantworte(frage: str, suche: Suche, sprachmodell: Sprachmodell, anzahl: int = 5) -> Antwort:
    treffer = suche.suche(frage, anzahl)
    text = sprachmodell.antworte(SYSTEM_PROMPT, baue_nachricht(frage, treffer))
    return Antwort(text=text.translate(UNSICHTBARE_ZEICHEN), treffer=treffer)
