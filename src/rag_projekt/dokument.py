"""Das einheitliche Format, in das jeder Loader seine Quelle umwandelt."""

from dataclasses import dataclass


@dataclass
class Dokument:
    """Ein zusammenhängendes Textstück aus einer Quelle, z. B. ein Paragraph."""

    text: str
    quelle: str  # z. B. "BGB § 536" oder eine URL
    titel: str = ""
    gliederung: str = ""  # Lage im Gesetz, z. B. "Mietverhältnisse über Wohnraum › Die Miete"
