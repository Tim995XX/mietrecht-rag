"""Der eigentliche RAG-Schritt: passende Abschnitte suchen und daraus eine Antwort erzeugen."""

from dataclasses import dataclass

from rag_projekt.llm import Sprachmodell
from rag_projekt.suche import Suche, Treffer

SYSTEM_PROMPT = """Du beantwortest Fragen zum deutschen Mietrecht.

Regeln:
- Antworte ausschließlich auf Grundlage der mitgeschickten Gesetzesabschnitte, nicht aus eigenem Wissen.
- Belege jede Aussage mit der Quelle in eckigen Klammern, genau so geschrieben wie über dem Abschnitt, z. B. [BGB § 536].
- Wenn die Abschnitte die Frage nicht beantworten, sage das ehrlich, statt zu raten.
- Antworte auf Deutsch, in wenigen Sätzen und so, dass Laien es verstehen."""


@dataclass
class Antwort:
    text: str
    treffer: list[Treffer]  # die Abschnitte, die das Sprachmodell zu sehen bekam


def baue_nachricht(frage: str, treffer: list[Treffer]) -> str:
    """Setzt die gefundenen Abschnitte und die Frage zu einer Nachricht zusammen."""
    abschnitte = "\n\n".join(
        f"[{t.abschnitt.quelle}] {t.abschnitt.titel}\n{t.abschnitt.text}" for t in treffer
    )
    return f"Gesetzesabschnitte:\n\n{abschnitte}\n\nFrage: {frage}"


def beantworte(frage: str, suche: Suche, sprachmodell: Sprachmodell, anzahl: int = 5) -> Antwort:
    treffer = suche.suche(frage, anzahl)
    text = sprachmodell.antworte(SYSTEM_PROMPT, baue_nachricht(frage, treffer))
    return Antwort(text=text, treffer=treffer)
