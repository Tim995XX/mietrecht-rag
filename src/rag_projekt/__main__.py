"""Kommandozeilen-Programm: Fragen zum Mietrecht stellen.

Start mit:  python -m rag_projekt
"""

import requests

from rag_projekt.anreicherung import lade_beispielfragen
from rag_projekt.antwort import beantworte
from rag_projekt.llm import lade_sprachmodell
from rag_projekt.loader.gesetz import lade_mietrecht
from rag_projekt.suche import Suche
from rag_projekt.zerlegen import zerlege

HINWEIS = "Hinweis: Automatisch erzeugte Antwort, keine Rechtsberatung."


def main():
    # Zuerst das Sprachmodell, damit ein fehlender Schlüssel sofort auffällt
    # und nicht erst nach dem langsamen Laden des Embedding-Modells.
    sprachmodell = lade_sprachmodell()
    print("Lade Gesetz und Suchmodell ...")
    # Beispielfragen je Abschnitt: Sieger der Messungen in Etappe 4, Schritt 2b (siehe PLAN.md)
    suche = Suche(zerlege(lade_mietrecht()), beispielfragen=lade_beispielfragen())

    print(f"Bereit ({sprachmodell.modell}). Frage eingeben, leere Zeile beendet.\n")
    while frage := input("Frage: ").strip():
        try:
            antwort = beantworte(frage, suche, sprachmodell)
        except requests.RequestException as fehler:
            print(f"\nDas Sprachmodell ist gerade nicht erreichbar: {fehler}\n")
            continue
        print(f"\n{antwort.text}\n")
        print("Gefundene Abschnitte:")
        # Platz statt Wert: Die RRF-Punktzahl (≈ 0,03) sagt für sich allein nichts aus
        for platz, treffer in enumerate(antwort.treffer, start=1):
            print(f"  {platz}. {treffer.abschnitt.quelle}: {treffer.abschnitt.titel}")
        print(f"\n{HINWEIS}\n")


if __name__ == "__main__":
    main()
