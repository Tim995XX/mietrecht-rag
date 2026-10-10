"""Die Sprachmodell-Steckdose.

Groq, Ollama und viele andere Anbieter bieten dieselbe, von OpenAI eingeführte
Schnittstelle an ("OpenAI-kompatibel"). Deshalb reicht eine einzige Klasse:
Die Anbieter unterscheiden sich nur in Adresse, Modellname und API-Schlüssel.

Welcher Anbieter benutzt wird, steht in der Datei `.env` (Vorlage: `.env.example`).
"""

import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import requests
from dotenv import load_dotenv

ENV_DATEI = Path(__file__).resolve().parents[3] / ".env"
MAX_VERSUCHE = 8  # erster Versuch plus bis zu sieben Wiederholungen (ganze Paragraphen = längere Eingaben)
STANDARD_WARTEZEIT = 20  # Sekunden, falls der Anbieter keine Wartezeit nennt
MAX_WARTEZEIT = 120  # längere Wartezeiten deuten auf ein erschöpftes Tageslimit hin


@dataclass
class Anbieter:
    basis_url: str
    modell: str
    # Bewertet in der Evaluation die Antworten; bewusst aus einer anderen Modellfamilie.
    # gpt-oss-20b hat im Vergleich gleichartige Antworten widersprüchlich bewertet.
    pruefer_modell: str
    schluessel_variable: str | None  # Name der Umgebungsvariable mit dem API-Schlüssel


ANBIETER = {
    "groq": Anbieter(
        "https://api.groq.com/openai/v1", "openai/gpt-oss-120b", "qwen/qwen3.8-27b", "GROQ_API_KEY"
    ),
    # Ollama läuft auf dem eigenen Rechner und braucht keinen Schlüssel.
    "ollama": Anbieter("http://localhost:11434/v1", "qwen3.5:4b", "qwen3.5:4b", None),
}


class Sprachmodell:
    def __init__(self, basis_url: str, modell: str, schluessel: str | None = None, timeout: int = 300):
        self.basis_url = basis_url
        self.modell = modell
        self.schluessel = schluessel
        self.timeout = timeout  # großzügig, weil lokale Modelle auf der CPU langsam sind

    def antworte(self, system: str, nachricht: str) -> str:
        """Schickt eine Anweisung (`system`) und eine Nachricht und gibt die Antwort zurück.

        Kostenlose Anbieter begrenzen die Tokens pro Minute (Groq: 8.000). Wird die
        Grenze erreicht (Status 429), warten wir so lange, wie der Anbieter in der
        Kopfzeile "retry-after" angibt, und versuchen es erneut.
        """
        kopfzeilen = {"Authorization": f"Bearer {self.schluessel}"} if self.schluessel else {}
        for versuch in range(MAX_VERSUCHE):
            antwort = requests.post(
                f"{self.basis_url}/chat/completions",
                headers=kopfzeilen,
                json={
                    "model": self.modell,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": nachricht},
                    ],
                    "temperature": 0,  # möglichst gleiche Antworten auf gleiche Fragen
                },
                timeout=self.timeout,
            )
            if antwort.status_code != 429 or versuch == MAX_VERSUCHE - 1:
                break
            wartezeit = float(antwort.headers.get("retry-after", STANDARD_WARTEZEIT))
            if wartezeit > MAX_WARTEZEIT:
                print(f"Anfragelimit erreicht, Wartezeit {wartezeit:.0f} s, gebe auf: {antwort.text[:300]}",
                      file=sys.stderr)
                break
            print(f"Anfragelimit erreicht, warte {wartezeit:.0f} s ...", file=sys.stderr)
            time.sleep(wartezeit)

        antwort.raise_for_status()
        return antwort.json()["choices"][0]["message"]["content"]


def lade_sprachmodell(env_datei: Path = ENV_DATEI, pruefer: bool = False) -> Sprachmodell:
    """Erzeugt das Sprachmodell anhand der Einstellungen LLM_ANBIETER und LLM_MODELL.

    Mit `pruefer=True` stattdessen das Prüfer-Modell für die Evaluation (LLM_PRUEFER_MODELL).
    """
    load_dotenv(env_datei)
    name = os.getenv("LLM_ANBIETER", "groq")
    if name not in ANBIETER:
        raise ValueError(f"Unbekannter LLM_ANBIETER {name!r}, möglich sind: {', '.join(ANBIETER)}")

    anbieter = ANBIETER[name]
    schluessel = None
    if anbieter.schluessel_variable:
        schluessel = os.getenv(anbieter.schluessel_variable)
        if not schluessel:
            raise RuntimeError(
                f"{anbieter.schluessel_variable} fehlt. Bitte in {env_datei.name} eintragen "
                "(Vorlage: .env.example)."
            )

    if pruefer:
        modell = os.getenv("LLM_PRUEFER_MODELL", anbieter.pruefer_modell)
    else:
        modell = os.getenv("LLM_MODELL", anbieter.modell)
    return Sprachmodell(anbieter.basis_url, modell, schluessel)
