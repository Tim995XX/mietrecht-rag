# Mietrecht-Assistent: RAG für deutsches Mietrecht

[![CI](https://github.com/Tim995XX/mietrecht-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/Tim995XX/mietrecht-rag/actions/workflows/ci.yml)

Ein Frage-Antwort-System, das Fragen zum deutschen Mietrecht in Alltagssprache beantwortet und
jede Aussage mit dem passenden Gesetzesabschnitt belegt. Es sucht zuerst die relevanten
Paragraphen und lässt ein Sprachmodell nur auf deren Grundlage antworten
(Retrieval-Augmented Generation, RAG). Alles läuft kostenlos: Embeddings lokal auf der CPU,
das Sprachmodell über einen kostenlosen API-Zugang oder lokal mit Ollama.

> Automatisch erzeugte Antworten, keine Rechtsberatung.

![Weboberfläche: Antwort mit Quellenangabe [BGB § 551], darunter die gefundenen Gesetzesabschnitte zum Aufklappen](docs/bilder/weboberflaeche.png)

## Das Problem

Mieter fragen „Wie hoch darf die Kaution sein?“, das Gesetz spricht von „Mietsicherheit“
(§ 551 BGB). Mieter schreiben „Mein Parkett ist nach zehn Jahren abgelaufen“, das Gesetz
regelt „Veränderungen oder Verschlechterungen durch vertragsgemäßen Gebrauch“ (§ 538).
Eine reine Vektorsuche findet bei solchen Fragen oft nicht den richtigen Paragraphen, und
dann kann auch das beste Sprachmodell nicht richtig antworten: In der ersten Messung waren
Antworten zu 96 % korrekt, wenn die Suche den richtigen Abschnitt fand, und nur zu 17 %,
wenn nicht. **Die Suche ist der Engpass**, deshalb liegt der Schwerpunkt dieses Projekts dort.

## Wie es funktioniert

```
Gesetz als XML (gesetze-im-internet.de)
  → Loader → Paragraphen → in Abschnitte zerlegen (an Absätzen bzw. Nummern, ≤ 200 Wörter)
  → Embeddings (intfloat/multilingual-e5-base, lokal)
  → zusätzlich 8 Beispielfragen je Abschnitt in Alltagssprache (einmalig vom Sprachmodell erzeugt)

Frage → Embedding → zwei Ranglisten: Frage ↔ Gesetzestext und Frage ↔ Beispielfragen
      → verschmolzen mit Reciprocal Rank Fusion → Top 5 Abschnitte
      → Teile eines geteilten Paragraphen durch den ganzen Paragraphen ersetzen
      → Sprachmodell antwortet nur daraus, mit Quelle in eckigen Klammern [BGB § 551]
```

- **Daten:** BGB §§ 535–580a (105 Paragraphen → 129 Abschnitte) und die
  Betriebskostenverordnung (8 Abschnitte), denn Nebenkosten sind das häufigste Thema
  der Mieterberatung, stehen aber nicht im BGB.
- **Beispielfragen („Doc2Query“):** Statt die Frage bei jeder Suche umzuschreiben, schreibt
  das Sprachmodell einmalig zu jedem Abschnitt Fragen, wie Laien sie stellen würden. Die Suche
  vergleicht dann Frage mit Frage. Das kostet im Betrieb nichts und bleibt unter einer Sekunde.
- **Reciprocal Rank Fusion:** Frage ↔ Frage ähnelt sich schon wegen der Satzform stärker als
  Frage ↔ Gesetzestext. Ein direkter Vergleich der Werte ließ die Beispielfragen 337 von 340
  Plätzen gewinnen. RRF verbindet deshalb nur die Plätze beider Listen.
- **Ganze Paragraphen mitgeben:** Lange Paragraphen sind für die Suche an Absätzen geteilt.
  Findet die Suche einen Teil, bekommt das Sprachmodell trotzdem den ganzen Paragraphen, denn
  Regel und Ausnahme stehen oft in verschiedenen Absätzen (z. B. § 559: Abs. 3a gefunden, die
  8-%-Regel steht in Abs. 1). Die Suche selbst bleibt unverändert.
- **Vektorsuche mit NumPy** statt Vektordatenbank: Bei 137 Abschnitten ist das schneller und
  einfacher. Die Vektoren werden zwischengespeichert.
- **Austauschbares Sprachmodell:** Eine Klasse für die OpenAI-kompatible Schnittstelle;
  Groq (`openai/gpt-oss-120b`, kostenlos) oder Ollama (lokal) per `.env`.
- **Oberflächen:** Kommandozeile und Weboberfläche (Streamlit) mit aufklappbaren Quelltexten.

## Evaluation

Jede Änderung wurde gemessen, bevor sie übernommen wurde.

- **Fragenkatalog:** 38 Fragen (28 Alltagssprache, 6 Fachsprache, 4 außerhalb der Daten), mit
  erwarteten Paragraphen und einer am Gesetzestext geprüften Kernaussage.
- **Holdout:** 30 weitere Fragen, geschrieben von einem separaten KI-Agenten, der weder die
  Suche noch den Katalog kannte. Themen gewichtet nach der Beratungsstatistik des Deutschen
  Mieterbunds. Nur hier zeigt sich, ob eine Verbesserung auch bei unbekannten Fragen hilft.
- **Suche:** Treffer@5 (richtiger Paragraph unter den ersten 5) und MRR.
- **Antworten:** automatisch (richtige Quelle zitiert, nur vorliegende Quellen zitiert) und
  durch ein Prüfer-Modell aus einer anderen Modellfamilie (`qwen3.8-27b`, „LLM-as-a-Judge“):
  korrekt und belegt. Der Prüfer wurde an 12 Antworten mit menschlicher Bewertung abgeglichen.
- **Vorab festgelegte Entscheidungsregel:** Ein Baustein kommt nur in die Endfassung, wenn er
  auf dem Holdout mindestens 2 Fragen mehr unter die Top 5 bringt oder bei gleichem Ergebnis
  schneller ist.
- **Mehrere Läufe:** Antworten streuen trotz `temperature: 0` um mehrere Fragen je Lauf.
  Vergleiche von Antworten stützen sich deshalb auf je 3 Läufe.

## Ergebnisse

**Suche**, Treffer@5 (nur BGB):

| Variante | Holdout (25 Fragen) | Katalog (34 Fragen) |
|---|---|---|
| Nur Vektorsuche | 0,76 | 0,82 |
| Synonymliste (Alltagswort → Gesetzeswort) | 0,88 | 1,00 * |
| **Beispielfragen + RRF (Endfassung)** | **0,96** | 0,82 |
| Synonymliste + Beispielfragen | 0,92 | 0,91 |

\* Die Synonymliste entstand, als die Fehlschläge des Katalogs schon bekannt waren; dieser
Wert ist geschönt. Der Holdout zeigt den ehrlichen Gewinn.

**Antworten** auf dem Katalog, Anteil korrekt, je 3 Läufe:

| Suche | Läufe | Mittel |
|---|---|---|
| Nur Vektorsuche | 0,78 / 0,82 / 0,82 | 0,81 |
| **Beispielfragen + RRF** | 0,87 / 0,87 / 0,87 | **0,87** |

Die Beispielfragen beheben stabil die Alltagsfragen zu Kaution, Eigenbedarf, Kündigungsfrist
und Hausverkauf, verlieren aber zwei von sechs Fachfragen.

**Ganze Paragraphen mitgeben**, 30 frische Fragen (26 beantwortbar, 4 außerhalb), je 3 Läufe:

| Eingabe | beantwortbar korrekt | außerhalb richtig abgelehnt |
|---|---|---|
| Nur gefundene Abschnitte | 22 / 22 / 20 (Mittel 21,33) | 3 / 3 / 4 |
| **Ganze Paragraphen** | 22 / 23 / 22 (Mittel **22,33**) | 4 / 4 / 3 |

Die vorab festgelegte Grenze (+1 Frage im Mittel) wurde genau erreicht; der Vorteil liegt im
Bereich der Streuung zwischen Läufen. Stabil ist nur eine Frage, bei der die Regel in einem
anderen Absatz stand (in 3 von 3 Läufen korrekt statt 0 von 3). Preis: längere Eingaben.

**Nebenkosten** (20 eigene Testfragen, ebenfalls von einem separaten KI-Agenten geschrieben),
Treffer@5 mit Beispielfragen:

| Durchsucht | Treffer@5 |
|---|---|
| nur BGB | 0,45 |
| **BGB + Betriebskostenverordnung** | **0,85** |

Die Betriebskostenverordnung ist fein zerlegt, eine Kostenart je Abschnitt. Das wurde an 14
weiteren, unabhängigen Fragen geprüft: dort gleich gut wie Abschnitte bis 200 Wörter, auf Katalog
und Holdout eine Frage besser. Auf Katalog und Holdout kostet die zusätzliche Quelle damit
nichts (0,82 und 0,96 wie ohne sie).

## Verworfene Ansätze

- **Reranker** (`BAAI/bge-reranker-v2-m3`, Cross-Encoder): verschlechterte die Endfassung auf dem
  Holdout von 0,96 auf 0,84 und brauchte rund 60 Sekunden je Frage auf der CPU. Er gleicht alle
  Varianten auf etwa denselben Wert an: Schwache Suchen hebt er, starke zieht er herunter. Eine
  Einzelfallanalyse zeigte die Ursache: Denselben Inhalt bewertet er in Alltagssprache rund
  190-mal höher als im Gesetzeswortlaut.
- **Beste Übereinstimmung statt RRF** beim Verrechnen der Beispielfragen: Die Beispielfragen
  verdrängten den Gesetzestext fast vollständig (siehe oben).
- **Frage vor der Suche umformulieren lassen:** nicht weiter verfolgt. Die Beispielfragen
  erreichten schon 24 von 25 Holdout-Fragen, mehr als +1 war nicht möglich, und im Betrieb
  hätte jede Frage eine zusätzliche Anfrage an das Sprachmodell gekostet.
- **Prompt-Regel „Fristen vorrechnen“:** machte den Rechenfehler sichtbar, behob ihn aber nicht.
- **Stichwortsuche BM25** als dritte Rangliste: fand zwar „Grundsteuer“, verlor aber insgesamt
  7 von 93 Fragen (Holdout −5). Laienfragen und Gesetz benutzen selten dieselben Wörter
  („verkauft“ gegen „veräußert“); übrig bleiben Füllwörter, die falsche Paragraphen nach vorn
  ziehen.

## Bekannte Grenzen

- **Fragen außerhalb der Daten:** Auf dem Holdout lehnte das System im ersten Lauf nur 2 von 5
  solchen Fragen richtig ab, die übrigen beantwortete es mit einem nur entfernt passenden
  Paragraphen (weitere Läufe folgen).
- **Fristen:** „zum Ablauf des übernächsten Monats“ wird wiederholt als „zwei Monate“ statt
  knapp drei wiedergegeben, obwohl der Gesetzestext richtig zitiert wird.
- **Der Prüfer ist bei „belegt“ unzuverlässig:** Er sagte in allen 12 abgeglichenen Fällen ja,
  die menschliche Bewertung nur in 2 von 5.
- **Kleine Fragensätze:** Eine Frage entspricht 3–4 Prozentpunkten. Der Holdout diente
  inzwischen mehrfach als Maßstab und ist damit nicht mehr ganz unabhängig.
- **Seltene Fachwörter:** „Grundsteuer auf Mieter umlegen – geht das?“ findet den passenden
  Abschnitt nicht, obwohl er nur aus einem Satz mit dem Wort „Grundsteuer“ besteht. Das
  Embedding-Modell gewichtet die übrigen Wörter stärker. Eine Stichwortsuche (BM25) löst das,
  schadet aber an anderer Stelle mehr (siehe oben).
- Keine Rechtsprechung, keine Heizkostenverordnung, keine Mietspiegel.

## Installation und Start

Voraussetzungen: Python ≥ 3.11 und einige GB Speicherplatz für PyTorch und das Embedding-Modell.

```bash
python -m venv .venv
source .venv/bin/activate
# PyTorch in der CPU-Version, sonst lädt pip die große CUDA-Version
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -e ".[dev,web]"

cp .env.example .env   # Anbieter wählen und ggf. kostenlosen Groq-Schlüssel eintragen
```

```bash
streamlit run src/rag_projekt/web.py        # Weboberfläche, http://localhost:8510
python -m rag_projekt                       # Kommandozeile

python -m rag_projekt.evaluation suche --beispielfragen
python -m rag_projekt.evaluation suche --beispielfragen --fragen evaluation/holdout.json
python -m rag_projekt.evaluation antworten --beispielfragen
pytest                                      # Tests
```

Beim ersten Start werden das Gesetz und das Embedding-Modell heruntergeladen und die Vektoren
berechnet (1–2 Minuten), danach kommen sie aus dem Zwischenspeicher.

## Projektaufbau

```
src/rag_projekt/
  loader/gesetz.py   Gesetze von gesetze-im-internet.de laden (XML → Dokumente)
  zerlegen.py        Paragraphen in Abschnitte teilen
  suche.py           Vektorsuche, Beispielfragen mit RRF, optional Synonyme und Reranker
  anreicherung.py    Beispielfragen erzeugen, Frage umformulieren (Evaluation)
  register.py        Synonymliste
  antwort.py         Prompt, Antwort erzeugen, Zitate erkennen
  llm/               Sprachmodell-Anbindung (Groq, Ollama)
  evaluation.py      Suche und Antworten messen
  abgleich.py        Prüfer-Modell mit menschlicher Bewertung abgleichen
  web.py             Weboberfläche (Streamlit)
register/            Synonymliste, Beispielfragen
evaluation/          Fragenkatalog, Holdout, Ergebnisse aller Messläufe
PLAN.md              ausführliches Projekttagebuch mit allen Messungen und Entscheidungen
```

## Nächste Schritte

- Seltene Fachwörter anders erkennen, z. B. Stichwortsuche nur über die Beispielfragen
- Fragen außerhalb der Daten zuverlässiger ablehnen; Fristen richtig wiedergeben
- Prüfer, der jede Aussage einzeln gegen die Quelle prüft (Claim Decomposition)
- Webseiten als weitere Quelle (Link einfügen → Fragen zur Seite stellen)

## Hinweis

Dieses Projekt wurde mithilfe von Claude (Anthropic) erstellt.

## Lizenz

MIT, siehe [LICENSE](LICENSE). Die Gesetzestexte stammen von gesetze-im-internet.de und sind als amtliche Werke gemeinfrei (§ 5 UrhG).
