"""Weboberfläche: Fragen zum Mietrecht im Browser stellen.

Start mit:  streamlit run src/rag_projekt/web.py
Danach ist die App unter http://localhost:8510 erreichbar (Port in .streamlit/config.toml)

Streamlit führt dieses Skript bei jeder Eingabe von oben bis unten neu aus. Was dabei
erhalten bleiben soll, liegt entweder im Cache (Modelle, einmal für alle Besucher) oder in
st.session_state (der bisherige Verlauf, je Browser-Tab).
"""

import requests
import streamlit as st

from rag_projekt.anreicherung import lade_beispielfragen
from rag_projekt.antwort import HINWEIS, Antwort, beantworte, ist_zitiert
from rag_projekt.llm import Sprachmodell, lade_sprachmodell
from rag_projekt.loader.gesetz import lade_alle_quellen
from rag_projekt.suche import Suche
from rag_projekt.zerlegen import zerlege

BEISPIELE = [
    "Wie hoch darf die Kaution höchstens sein?",
    "Muss ich den Hausmeister über die Nebenkosten bezahlen?",
    "Mein Vermieter hat das Haus verkauft. Gilt mein Mietvertrag noch?",
    "Die Heizung ist seit zwei Wochen kaputt. Darf ich weniger Miete zahlen?",
]


@st.cache_resource(show_spinner="Lade Gesetze und Suchmodell (beim ersten Start 1–2 Minuten) ...")
def lade_system() -> tuple[Suche, Sprachmodell]:
    """Wie im Kommandozeilen-Programm: Beispielfragen je Abschnitt (Sieger aus Etappe 4)."""
    sprachmodell = lade_sprachmodell()
    suche = Suche(zerlege(lade_alle_quellen()), beispielfragen=lade_beispielfragen())
    return suche, sprachmodell


def markdown_sicher(text: str) -> str:
    """Streamlit liest "$...$" als Formel und einzelne Zeilenumbrüche als Leerzeichen."""
    return text.replace("$", r"\$").replace("\n", "  \n")


def zeige_antwort(antwort: Antwort):
    st.markdown(markdown_sicher(antwort.text))
    with st.expander(f"Gefundene Gesetzesabschnitte ({len(antwort.treffer)})"):
        # Platz statt Wert: Die RRF-Punktzahl (≈ 0,03) sagt für sich allein nichts aus
        for platz, treffer in enumerate(antwort.treffer, start=1):
            abschnitt = treffer.abschnitt
            marke = " · in der Antwort zitiert" if ist_zitiert(abschnitt, antwort.text) else ""
            st.markdown(f"**{platz}. {abschnitt.quelle}: {abschnitt.titel}**{marke}")
            st.markdown(markdown_sicher(abschnitt.text))
    st.caption(HINWEIS)


st.set_page_config(page_title="Mietrecht-Assistent", page_icon="⚖️")
st.title("Mietrecht-Assistent")
st.write(
    "Stellen Sie eine Frage zum deutschen Mietrecht. Die Antwort stützt sich nur auf "
    "Gesetzesabschnitte, die eine Suche zu Ihrer Frage findet, und nennt sie als Quelle."
)

with st.sidebar:
    st.header("Was wird durchsucht?")
    st.write(
        "- BGB §§ 535–580a (Mietrecht)\n"
        "- Betriebskostenverordnung (welche Nebenkosten umgelegt werden dürfen)"
    )
    st.write(
        "Nicht enthalten sind z. B. Urteile, die Heizkostenverordnung und Mietspiegel. "
        "Jede Frage wird einzeln beantwortet, ohne Bezug auf frühere Fragen."
    )
    st.header("Beispielfragen")
    # Erst alle Knöpfe zeichnen, dann auswerten (st.button ist nur im Durchlauf nach dem Klick True)
    geklickt = [b for b in BEISPIELE if st.button(b, width="stretch")]
    beispiel = geklickt[0] if geklickt else None

suche, sprachmodell = lade_system()
if "verlauf" not in st.session_state:
    st.session_state.verlauf = []  # Liste von (Frage, Antwort)

for frage, antwort in st.session_state.verlauf:
    st.chat_message("user").write(frage)
    with st.chat_message("assistant"):
        zeige_antwort(antwort)

if frage := st.chat_input("Ihre Frage zum Mietrecht") or beispiel:
    st.chat_message("user").write(frage)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Suche passende Abschnitte und formuliere die Antwort ..."):
                antwort = beantworte(frage, suche, sprachmodell, ganze_paragraphen=True)
        except requests.RequestException as fehler:
            st.error(f"Das Sprachmodell ist gerade nicht erreichbar: {fehler}")
        else:
            zeige_antwort(antwort)
            st.session_state.verlauf.append((frage, antwort))
