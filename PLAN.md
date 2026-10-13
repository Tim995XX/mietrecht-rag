# Projektplan: RAG-System für deutsches Mietrecht

**Ziel:** Ein Frage-Antwort-System (RAG), das Fragen zum deutschen Mietrecht beantwortet
und dabei die passenden Paragraphen als Quelle nennt. Später erweiterbar auf beliebige
Websites (Link einfügen → Fragen zur Seite stellen). Portfolio-Projekt für Bewerbungen.

## Als Nächstes (Stand 2026-10-06)

Alles ist vorbereitet; es fehlen nur die Läufe mit Groq (höchstens ≈ 3 Antwort-Läufe pro Tag, Tageslimit Tokens).
Läufe **abwechselnd** starten (standard, streng, standard …), damit Tagesschwankungen des Anbieters beide Varianten gleich treffen.
Bricht ein Lauf ab (Netzwerk, Limit), Ergebnisdatei löschen und wiederholen. Laptop währenddessen nicht in den Ruhezustand.

| Tag | Läufe | Befehl |
|---|---|---|
| 1 ✅ (2026-10-02) | frisch standard 1 · frisch streng 1 · frisch standard 2 | `.venv/bin/python -m rag_projekt.evaluation antworten --beispielfragen --fragen evaluation/mietrecht_frisch.json` bzw. mit `--prompt streng` |
| 2 ✅ (2026-10-03) | frisch streng 2 · frisch standard 3 · frisch streng 3 | wie Tag 1 |
| 3 ✅ (2026-10-04 / 06) | Holdout ohne D: Lauf 2 ✅ · Lauf 3 ✅ (2026-10-06, nach zwei Netzwerkabbrüchen am 04.) | `.venv/bin/python -m rag_projekt.evaluation antworten --fragen evaluation/holdout.json` |

Auswertung strenger Prompt erledigt: **verworfen** (siehe Etappe 4, „Nichts gefunden“ Stufe 2). Holdout D gegen ohne ist mit je 3 Läufen **abgeschlossen** (Ergebnis in Etappe 4, Schritt 2b). Alle geplanten Läufe sind erledigt; nächster inhaltlicher Schritt laut Plan: Schritt 4 (Fehler beim Anwenden des Gesetzestexts: 113, 119, 126).

## Rahmenbedingungen

- **Keine Kosten:** Embeddings laufen lokal. Als Sprachmodell kommt ein lokales Modell
  (Ollama) oder ein kostenloser API-Anbieter in Frage (Entscheidung in Etappe 2).
- **Hardware:** Laptop mit AMD Ryzen (8 Kerne), 14 GB RAM, keine eigene Grafikkarte.
  Nur kleine lokale Sprachmodelle (3–4 Mrd. Parameter) sind machbar, und die sind langsam.
- **Keine Veröffentlichung ohne ausdrückliche Zustimmung:** kein GitHub-Remote, kein Push.
- **Arbeitsweise:** Jeder Schritt wird ausführlich erklärt. Ein Commit pro
  abgeschlossenem, funktionierendem Schritt.

## Architektur

```
Quellen (Gesetz-XML, Website, PDF)
   → Loader (einer pro Quellentyp) → einheitliches Format: Dokument(text, quelle, titel)
   → in Abschnitte zerlegen → Embeddings → Vektordatenbank
Frage → passende Abschnitte suchen → Frage + Abschnitte an Sprachmodell → Antwort mit Quellen
```

Zwei austauschbare Stellen ("Steckdosen"):
1. **Loader:** Neue Quellentypen brauchen nur einen neuen Loader.
2. **Sprachmodell:** Der Anbieter wird per Einstellung gewählt (z. B. `LLM_ANBIETER=ollama`).

## Etappe 1: Grundgerüst und Daten ✅

- [x] Schritt 1: Virtuelle Umgebung (`.venv`)
- [x] Schritt 2: Ordnerstruktur (src-Layout) und `pyproject.toml`
- [x] Schritt 3: Git-Repository und `.gitignore` (nur lokal)
- [x] Schritt 4: Gesetzes-Loader (`loader/gesetz.py`), 105 Paragraphen BGB §§ 535–580a
- [x] Schritt 5: Tests mit `pytest` für den Loader (`tests/test_gesetz.py`, 9 Tests); überflüssiges `import io` entfernt

## Etappe 2: Suche und Antworten

- [x] Paragraphen in Abschnitte zerlegen (`zerlegen.py`): bis 200 Wörter ein Paragraph = ein Abschnitt, längere an Absätzen „(n)“ geteilt und wieder gruppiert; 105 Paragraphen → 129 Abschnitte, Quelle z. B. „BGB § 569 Abs. 1–2“
- [x] Lokales, mehrsprachiges Embedding-Modell auswählen: `intfloat/multilingual-e5-base` (sentence-transformers, PyTorch als CPU-Version)
- [x] Suche bauen (`suche.py`): bewusst NumPy statt Vektordatenbank (129 Abschnitte); Vektoren werden in `daten/` zwischengespeichert
  - Erster Eindruck: Fragen mit Gesetzesvokabular klappen (Mieterhöhung, Modernisierung), Alltagswörter nicht: „Kaution“ → § 551 erst Platz 16, „Schimmel, weniger zahlen“ → § 536 Platz 14, „Eigenbedarf“ → § 573 Platz 8. Ursache: Wortschatz-Lücke (Kaution ↔ Mietsicherheit). Titel vor dem Text einzubetten war unter drei getesteten Varianten die beste.
- [x] Sprachmodell-Steckdose (`llm/`): eine Klasse für die OpenAI-kompatible Schnittstelle; Anbieter per `.env` wählbar: **Groq** (Standard, `openai/gpt-oss-120b`, kostenlos, laut Vergleichsartikeln kein Training auf Nutzerdaten) oder **Ollama** (lokal). Recherche Sept. 2026: Gemini (Daten werden laut Google-Preisseite genutzt), Mistral (Handynummer, Opt-out nötig), OpenRouter (nur 50 Anfragen/Tag) verworfen
- [x] Prompt: nur auf Basis der gefundenen Paragraphen antworten und Quellen nennen (`antwort.py`)
  - Praxistest mit 6 Fragen: ehrliches „nichts gefunden“ klappt; Zitate schreibt das Modell eigenwillig (`[§ 558 Abs. 3]` ohne „BGB“, schmale Leerzeichen U+202F, feinere Absätze als vorgegeben); vereinzelt Aussagen ohne Beleg (Schimmel: „Mangel berechtigt zur Minderung“, obwohl § 536 nicht gefunden wurde; Modernisierung: „Ausgleichszahlung“ steht nicht in § 555d)
- [x] Kommandozeilen-Programm: Frage eingeben → Antwort mit Quellen (`python -m rag_projekt`)
  - Groq-Limit für gpt-oss-120b: 8.000 Tokens/Minute (≈ 3 Fragen/Minute), 1.000 Anfragen/Tag. Bei Status 429 wird gewartet und wiederholt.

## Etappe 3: Evaluation

- [x] Testdatensatz `evaluation/fragen.json`: 38 Fragen (28 Alltagssprache, 6 Fachsprache, 4 außerhalb des BGB-Mietrechts) mit erwarteten Paragraphen und am Gesetzestext geprüfter Kernaussage
- [x] Suche messen (`python -m rag_projekt.evaluation suche`): Treffer@1/3/5 und MRR, getrennt nach Alltags- und Fachsprache; Ergebnisse in `evaluation/ergebnisse/`
  - **Ausgangswert** (e5-base, 200 Wörter, Titel eingebettet): Treffer@5 = 0,82 (Alltag 0,79, Fach 1,00), MRR = 0,64. Nicht gefunden: Kaution (2×), Eigenbedarf (Platz 8), Kündigung per WhatsApp, Untervermietung, Hausverkauf
- [x] Antworten messen (`python -m rag_projekt.evaluation antworten [--anzahl N]`): automatisch (Suche richtig, richtige Quelle zitiert, nur vorliegende Quellen zitiert) plus Prüfer-Modell („LLM-as-a-Judge“: korrekt, belegt); Gruppen „suche ok“/„suche daneben“ trennen Such- von Modellfehlern
  - Zitate zählen nur in eckigen Klammern, tolerant geschrieben (mit/ohne „BGB“, beliebige Leerzeichen, mit/ohne Absatz)
  - Prüfer: `qwen/qwen3.8-27b` (andere Modellfamilie). `gpt-oss-20b` hat im Vergleich zwei gleichartige „nichts gefunden“-Antworten dreimal in Folge unterschiedlich bewertet
  - Laufzeit: 38 Fragen ≈ 20 Minuten (76 Anfragen, Groq-Minutenlimit)
  - **Ausgangswert** (Lauf 2026-09-24 17:00): korrekt 0,84 (Alltag 0,79, Fach 1,00, außerhalb 1,00), richtige Quelle 0,79, nur vorliegende Quellen zitiert 1,00. Liegt der richtige Abschnitt vor, ist die Antwort zu 96 % korrekt; fehlt er, nur zu 17 % → **die Suche ist der Engpass**
  - **Grenzen des Prüfers:** „belegt“ = 1,00 ist zu optimistisch. Stichprobe (7 Antworten) fand 2 übersehene Fälle: Frage 21 verdreht die Schonfrist aus § 569, Frage 22 verallgemeinert § 566a (Kaution) zu „Kauf bricht nicht Miete“. Frage 8: Modell rechnet 8 statt 9 Monate (vom Prüfer erkannt)
- [x] Prüfer abgleichen (`python -m rag_projekt.abgleich erstellen|auswerten`): 12 zufällig gewählte Antworten (Startwert 42), Bewertungsseite `evaluation/abgleich.html`
  - Referenz-Bewertung durch Claude (`evaluation/abgleich_claude.json`, **kein Mensch**, nicht blind): **korrekt 100 %** Übereinstimmung, **belegt nur 75 %**. Der Prüfer sagt bei „belegt“ immer ja; übersehen: Frage 7 (§ 550 falsch verallgemeinert), 8 (8 statt 9 Monate), 22 (§ 566a zu „Kauf bricht nicht Miete“ verallgemeinert). Bei 22 übernimmt der Prüfer sogar die falsche Deutung der Antwort
  - Folgerung: „korrekt“ ist verlässlich, „belegt“ überschätzt die Belegtheit deutlich (Referenz: 9/12 belegt, Prüfer: 12/12)
- [x] Menschliche Bewertung (`evaluation/abgleich.json`, 2026-09-27): Nutzer hat 7 der 12 Antworten bewertet, erste Runde blind (Seite zeigt keine Prüfer-Urteile); Fragen 7 und 8 danach korrigiert, **nicht mehr blind**, weil Claude vorher seine Sicht genannt hatte (8: 8 statt 9 Monate übersehen; 7: Notiz passte nicht zu „belegt = ja“)
  - korrekt: **100 %** Übereinstimmung mit dem Prüfer (5 Antworten); belegt: nur **40 %** (5 Antworten, Mensch 2× ja, Prüfer 5× ja)
  - Strittige Fälle: 7 und 22 bestätigt nicht belegt (wie Claude); 8 vom Mensch als belegt gewertet (Claude: Grenzfall). Zu 22 vermutete der Nutzer selbst, dass die Regel woanders stehen muss (§ 566, nicht gefunden)
  - Frage 2: Mensch sagt „nicht belegt“ bei ehrlichem „nichts gefunden“, die Regel der Bewertungsseite sagt „belegt“ → Auslegungsfrage, kein Prüferfehler
  - **Bestätigt:** „belegt“ vom Prüfer ist unzuverlässig (sagt immer ja) → Etappe 4, Schritt 4
- [x] Mess-Skript, das alle Werte auf einen Blick ausgibt (Tabelle nach Gruppen, Ergebnisse als JSON in `evaluation/ergebnisse/`)

## Etappe 4: Verbessern und belegen

Fehleranalyse aus Etappe 3 (Ursache → Lösung):
- **Hub-Abschnitt § 550** (34 Wörter, nur Allerweltswörter) steht bei 13 von 38 Fragen unter den Top 5 und verführt das Modell zu falschen Anwendungen (Frage 7) → Reranker; Prompt-Regel „Voraussetzungen prüfen“
- **Überdehnung** eines verwandten Paragraphen, wenn der richtige fehlt (Frage 22: § 566a statt § 566) → Synonyme (verkauft → veräußert); dieselbe Prompt-Regel
- **Rechenfehler** 8 statt 9 Monate (Frage 8): Modell setzt „zum Ablauf des übernächsten Monats“ als 2 statt knapp 3 Monate an → Prompt „Fristen Schritt für Schritt vorrechnen“; Erläuterung im Register
- **Prüfer** übernimmt die Deutung der Antwort → jede Aussage einzeln mit Fundstelle prüfen lassen

- [x] **Schritt 1: Prompt-Regeln**
  - „Fristen vorrechnen“: bestätigt die Ursache bei Frage 8 (Rechnung „2 + 3 + 3 = 8“), behebt sie aber nicht → wieder entfernt
  - „Voraussetzungen prüfen“: **behalten**. Wiederholungstest je 4×: Frage 22 überdehnt § 566a ohne Regel 2/4, mit Regel 0/4; Frage 7 ohne Regel 4/4 „nichts gefunden“ (obwohl § 573c vorlag), mit Regel 4/4 § 573c angewendet, aber mit „zwei Monaten“ (Wissenslücke → Erläuterungsregister)
  - Volle Läufe: korrekt 0,84 (Ausgangswert) → 0,79 (beide Regeln) → 0,78 (nur Voraussetzungen). Der Unterschied liegt in der Streuung: Frage 7 lieferte im Ausgangslauf zufällig „drei Monate“
  - **Methodische Erkenntnis:** Einzelne Läufe streuen um mehrere Fragen, trotz `temperature: 0`. Für Vergleiche jede Variante mehrmals laufen lassen (z. B. 3×) und Mittelwert samt Spannweite angeben; nur deutlich größere Unterschiede zählen
- [ ] **Schritt 2: Synonymliste** Alltagswort → Gesetzeswort (Kaution → Mietsicherheit, Nebenkosten → Betriebskosten, …)
  - [x] Liste `register/synonyme.json` (44 Einträge: Alltagswörter → Gesetzesbegriffe + Paragraphen), aus den Paragraphen erstellt, ohne Blick in `fragen.json`. Einschränkung: Die sechs Fehlschläge aus Etappe 3 standen schon im Plan und waren daher bekannt
  - [x] Beide Varianten gebaut (`register.py`, `Suche(synonyme=...)`, Mess-Skript `--synonyme frage|abschnitte|beide`); Alltagswort passt am Wortanfang („Kaution“ → „Kautionskonto“)
  - [x] Suche gemessen (deterministisch, ein Lauf je Variante genügt), Treffer@5 / MRR (Alltag):
    - ohne: 0,82 / 0,64 (0,79 / 0,58)
    - (a) Frage erweitern: 1,00 / 0,80 (1,00 / 0,78)
    - (b) Abschnitte ergänzen: 0,97 / 0,86 (0,96 / 0,83); Frage 22 (Hausverkauf) weiterhin nicht unter 10
    - beide: **1,00 / 0,88** (1,00 / 0,85)
    - § 550 unter den Top 5: ohne 11/34, (a) 4, (b) 8, beide 5
  - Erweiterung zum Erläuterungsregister (z. B. § 573c: Grundfrist knapp drei Monate, nach 5/8 Jahren sechs/neun Monate); als Erläuterung kennzeichnen, nicht als Gesetzestext
  - **Vorsicht:** Das sind die Fragen, deren Fehlschläge beim Schreiben der Liste bekannt waren → Werte sind geschönt. Beleg erst durch Holdout-Fragen
  - [x] Holdout `evaluation/holdout.json`: 30 Fragen (25 Alltag, 5 außerhalb), geschrieben von einem **frischen Subagenten** ohne Zugriff auf Synonymliste, Fragenkatalog und Plan (auf Wunsch des Nutzers statt eigener Fragen). Erst Fragen formuliert, dann Gesetz gelesen, nicht nachträglich umformuliert. Themen gewichtet nach DMB-Statistik (s. u.). Paragraphen und Kernaussagen von Claude am Gesetzestext geprüft, nichts geändert
  - [x] Holdout gemessen (`--fragen evaluation/holdout.json`), Treffer@5 / MRR (25 Fragen, 1 Frage = 0,04):
    - ohne: 0,76 / 0,59
    - (a) Frage erweitern: 0,84 / 0,73
    - (b) Abschnitte ergänzen: 0,84 / 0,76
    - beide: **0,88 / 0,75**
    - **Ehrliches Ergebnis:** Die Liste hilft auch bei unbekannten Fragen (+3 Fragen unter den Top 5, MRR +0,16), aber deutlich weniger als auf dem bekannten Katalog (0,82 → 1,00). Das bestätigt, dass die ersten Werte geschönt waren
    - Weiter verfehlt: 118 („abgelaufenes Parkett, ganz normal gewohnt“ → § 538; Liste kennt nur „Abnutzung, Gebrauchsspuren“), 126 („wie schnell komme ich aus dem Vertrag raus“ → § 573c; mit Abschnitt-Stichwörtern sogar schlechter), 114 (Schimmel + krank → § 569 nur Platz 7). Grenze einer Wortliste: Umschreibungen ohne Schlüsselwort werden nicht erkannt → Kandidaten: Umformulieren durch das Sprachmodell, Reranker
    - **Der Holdout ist jetzt „verbraucht“:** Wird die Liste anhand dieser Fehlschläge ergänzt, braucht es für einen neuen Beleg wieder neue, unbekannte Fragen
- [ ] **Schritt 2b: Umschreibungen erkennen (Ablationsstudie)**. Bausteine: **S** Synonymliste („beide“), **U** Sprachmodell formuliert die Frage um (Original + Umformulierung, keine §-Nummern), **D** Beispielfragen je Abschnitt (Doc2Query), **R** Reranker
  - Warum: Die Wortliste erkennt keine Umschreibungen (Holdout 118 „Parkett abgelaufen“ → § 538 erst auf Platz 47 bzw. 71; ein Reranker über die Top 20–30 käme da nicht hin)
  - [x] Gebaut: `anreicherung.py` (Umformulieren mit Zwischenspeicher je Lauf, damit U/U+D/S+U+D dieselben Umformulierungen bekommen; Beispielfragen erzeugen, fortsetzbar nach Abbruch), `register/beispielfragen.json` (129 Abschnitte × 8 = 1.032 Fragen, gpt-oss-120b), Suche: Beispielfragen als eigene Vektoren, Abschnitt zählt mit seinem besten Vektor; Cache-Dateiname mit Fingerabdruck der Texte; Mess-Skript `--umformulieren`, `--beispielfragen`, `--wiederholungen N` (Mittelwert + Spannweite)
  - Geprüft: Kein Abschnitt überschreitet 512 Tokens (max. 392 mit Stichwörtern), nichts wird abgeschnitten
  - Beobachtung Beispielfragen: teils über den Abschnitt hinaus (§ 542: „Kündigung bei zu später Miete“ gehört zu § 543); eine Frage zu § 536b ähnelt Holdout 112 (zufällig, aus dem Gesetz erzeugt)
  - [x] **Stufe 1 messen** (beide Fragensätze): ohne, S (schon gemessen), U, D, U+D, S+U+D; Varianten mit U je 3 Läufe
    - [x] D und S+D gemessen (2026-09-27, deterministisch, ohne Groq; Einbetten der 1.032 Beispielfragen ≈ 1,5 Min., danach im Zwischenspeicher)
    - **Fehler in der Verrechnung gefunden:** Erster Lauf mit „der bessere Wert gewinnt“ (Text oder beste Beispielfrage): D verschlechterte den Katalog (0,82 → 0,71, Fach 1,00 → 0,67). Ursache: Frage ↔ Beispielfrage liegt schon wegen der Satzform höher (Mittel 0,93) als Frage ↔ Text (0,85); **337 von 340** Top-5-Plätzen kamen über Beispielfragen. Beispiel Frage 29: § 551 im Text auf Platz 1, verdrängt durch Beispielfragen anderer Paragraphen („Wie muss der Vermieter …“)
      Ergebnisdateien dieses fehlerhaften Laufs (nur als Beleg): `suche_holdout_2026-09-27_154833/155027`, `suche_2026-09-27_155055/155125`
    - **Lösung: Reciprocal Rank Fusion (RRF)** in `suche.py`: Plätze statt Werte verbinden, 1/(60 + Platz Text) + 1/(60 + Platz beste Beispielfrage); k = 60 Standardwert, nicht eingestellt. Gleichstand teilt sich den Platz
    - Ergebnisse mit RRF, Treffer@5 / MRR:

      | Variante | Holdout (25) | Katalog (38) | Katalog Fach (6) |
      |---|---|---|---|
      | ohne | 0,76 / 0,59 | 0,82 / 0,64 | 1,00 |
      | S | 0,88 / 0,75 | 1,00 / 0,88 | 1,00 |
      | D | **0,96** / 0,77 | 0,82 / 0,67 | 0,67 |
      | S+D | 0,92 / **0,84** | 0,91 / 0,84 | 0,67 |
    - D bringt auf dem Holdout +5 Fragen gegenüber „ohne“ und +2 gegenüber S (erfüllt die Entscheidungsregel). Übrig bleibt nur 118 (Parkett → § 538, nicht unter 10); 126 (§ 573c) und 113 (§ 536a) jetzt gefunden
    - **Schwäche:** Fachfragen leiden (1,00 → 0,67). Die Beispielfragen sind Alltagssprache; Frage 29 „Mietsicherheit anlegen“: § 551 im Text Platz 1, über Beispielfragen Platz 112 → RRF zieht ihn herunter. Kandidat zur Behebung: Reranker (Stufe 2), nicht weiter an RRF drehen
    - Einschränkung: Der Holdout galt schon als „verbraucht“ (S wurde daran bewertet). Die Beispielfragen entstanden aber nur aus dem Gesetz, und die RRF-Korrektur wurde am Katalog (Frage 29) entdeckt, nicht am Holdout
    - [x] ~~Varianten mit U~~ **nicht gemessen** (2026-09-27, mit dem Nutzer entschieden): D erreicht auf dem Holdout schon 24/25, U+D kann höchstens +1 Frage bringen und damit die Entscheidungsregel (≥ 2 Fragen) nicht erfüllen. Außerdem bräuchte U im Betrieb bei jeder Frage eine zusätzliche Anfrage an das Sprachmodell (langsamer, abhängig von Groq), D wird einmal vorab berechnet. Ein angefangener Lauf wurde abgebrochen (`evaluation/ergebnisse/umformulierungen/lauf_1.json`, unvollständig, nicht im Git)
  - [x] **Stufe 2: Reranker** auf die besten Varianten aus Stufe 1 (D und S+D)
    - [x] Gebaut: `Suche(reranker=...)`, Mess-Skript `--reranker`; `BAAI/bge-reranker-v2-m3` (Cross-Encoder, 568 Mio. Parameter, ≈ 2,3 GB) sortiert die **Top 20** der Vektorsuche neu. Vorab festgelegt: Er bekommt die Originalfrage (ohne Synonyme) und „Quelle Titel + Text“ (ohne Stichwörter). Mess-Skript gibt jetzt die Suchzeit je Frage aus (Median)
    - Holdout gemessen (2026-09-27), Treffer@5 / MRR / Zeit je Frage:

      | Variante | ohne Reranker | mit Reranker |
      |---|---|---|
      | D | **0,96** / 0,77 / < 1 s | 0,84 / 0,65 / **63 s** |
      | S+D | 0,92 / **0,84** / < 1 s | 0,80 / 0,67 / 63 s |
    - **Der Reranker verschlechtert** um 3 Fragen und braucht 63 s je Frage auf der CPU (20 Paare, Median). Neu verfehlt: 112 (§ 536b, nicht unter 10), 129 (§ 566), bei D auch 126 (§ 573c), bei S+D auch 113 (§ 536a)
    - Vermutung: Der Reranker erkennt Wortüberschneidungen, aber nicht, dass ein Gesetzestext eine Alltagsfrage juristisch beantwortet; die Beispielfragen wurden dagegen aus unserem Gesetz erzeugt
    - [x] **Einzelfälle angesehen (2026-09-28), Vermutung für Frage 129 bestätigt:**
      - Der Reranker zieht den Hub **§ 550** nach vorn (129: Platz 1, 126: Platz 1), also das Gegenteil des Ziels „§ 550 seltener in den Top 5“. Bei 112 (Fenster undicht) landen § 573b und § 573 (Kündigung) vor § 536b
      - Technischer Fehler ausgeschlossen: Modell lädt vollständig (XLMRoberta, 1 Ausgabe, Sigmoid); Kontrolle Englisch „panda“ ↔ passender Satz 0,70, Unsinn 0,00002
      - Frage 129 („Haus verkauft, gilt mein Vertrag noch?“), Werte des Rerankers (0 bis 1):
        | Text | Wert |
        |---|---|
        | § 566 wie in der Suche (Quelle, Titel, Gesetzestext) | 0,002 |
        | § 550 (falscher Hub) | 0,014 |
        | nur Titel „Kauf bricht nicht Miete“ | 0,0003 |
        | § 566 Abs. 1, Gesetzeswortlaut | 0,0015 |
        | derselbe Inhalt in Alltagsdeutsch (von Claude formuliert) | **0,29** |
      - Gleicher Inhalt, ≈ 190-mal höherer Wert in Alltagssprache → Der Reranker scheitert an der **Gesetzessprache**, nicht am Inhalt. Nur ein Beispiel, aber ein deutliches
    - Weitere Läufe (2026-09-28), Treffer@5 / MRR / Treffer@1:

      | Variante | ohne Reranker | mit Reranker |
      |---|---|---|
      | Holdout ohne | 0,76 / 0,59 / 0,48 | 0,84 / 0,67 / 0,52 |
      | Katalog D | 0,82 / 0,67 / 0,53 | 0,85 / **0,85** / **0,82** |
      | Katalog D, nur Fach (6) | 0,67 | 0,83 |
      - Holdout ohne + R: +2 Fragen (111 Therme, 114 Schimmel + krank jetzt Platz 1), 113 fällt von 2 auf 5. Median 116 s je Frage
      - Katalog D + R: Treffer@1 steigt von 18 auf 28 von 34 Fragen; 12 Fragen rücken auf Platz 1. Frage 30 (Fach, Zeitmietvertrag) 8 → 1, **Frage 29 (§ 551) weiter nicht unter 10**. Verschlechtert: 24 (1 → 6), 28 (1 → 3), 22 (6 → 8), 9 (6 → 9). § 550 in den Top 5: 6 → 4
      - **Widerspruch:** Auf dem Katalog hilft der Reranker deutlich (vor allem Platz 1), auf dem Holdout mit D schadet er (−3 Fragen). Beide Fragensätze sind klein; die Ursache ist noch offen
    - [x] Katalog S+D + R und ohne + R gemessen (2026-09-28, je ≈ 45 Min. reine Rechenzeit; Laptop war zwischendurch im Ruhezustand, das Programm stand dann nur still). Ergebnisse `suche_2026-09-28_131622` (S+D + R), `suche_2026-09-28_170249` (ohne + R)
    - **Gesamtbild Reranker**, Treffer@5 / MRR / Treffer@1:

      | Variante | Holdout ohne R | Holdout mit R | Katalog ohne R | Katalog mit R | Katalog Fach (6) ohne → mit R |
      |---|---|---|---|---|---|
      | ohne | 0,76 / 0,59 / 0,48 | 0,84 / 0,67 / 0,52 | 0,82 / 0,64 / 0,53 | **0,91 / 0,87 / 0,85** | 1,00 → 1,00 |
      | D | **0,96** / 0,77 | 0,84 / 0,65 | 0,82 / 0,67 / 0,53 | 0,85 / 0,85 / 0,82 | 0,67 → 0,83 |
      | S+D | 0,92 / 0,84 | 0,80 / 0,67 | 0,91 / 0,84 / 0,79 | 0,88 / 0,85 / 0,82 | 0,67 → 0,83 |
      - Katalog ohne + R: 11 Fragen rücken auf Platz 1, darunter **1 und 2 (Kaution)**, vorher nicht unter 10, und 6 (Eigenbedarf) 8 → 1. Der Reranker kennt also selbst Kaution ↔ Mietsicherheit. Verschlechtert nur 24 (1 → 5). § 550 in den Top 5: 11 → 4
      - Katalog S+D + R: Verbessert 6, 13, 15, 25, 30, 33 (alle auf Platz 1); **verdrängt** 9 (1 → 9), 18 (1 → 7), 24 (1 → 6), 22 (1 → 4), 28 (1 → 3). Frage 29 (§ 551) bleibt nicht unter 10
      - **Deutung:** Mit Reranker landen alle Varianten ungefähr beim selben Wert (Holdout 0,80–0,84, Katalog 0,85–0,91), egal wie gut die Vektorsuche vorher war. Er hebt eine schwache Suche an („ohne“) und zieht eine starke herunter (D, S+D auf dem Holdout). Die Reihenfolge bestimmt dann fast nur noch der Reranker; die Vorstufe entscheidet nur, welche 20 Abschnitte er zu sehen bekommt. Seine Schwäche mit Gesetzessprache (Frage 129) begrenzt das Ergebnis nach oben
      - Der Widerspruch „Katalog hilft, Holdout schadet“ löst sich damit großteils auf: Er hilft dort, wo die Ausgangsvariante schwach ist (Katalog ohne, Katalog D, Fachfragen mit D), und schadet, wo sie schon stark ist
    - **Entscheidung nach der vorab festgelegten Regel:** `bge-reranker-v2-m3` kommt **nicht** in die Endfassung. Keine Variante mit Reranker erreicht auf dem Holdout den Wert von D ohne Reranker (0,96), und er braucht ≈ 60 s statt < 1 s je Frage. **Sieger von Schritt 2b: D** (Beispielfragen per RRF, ohne Synonymliste, ohne Reranker)
    - Offene Schwäche von D: Fachfragen im Katalog 0,67 (29, 30). Ein kleinerer Reranker könnte hier helfen, müsste aber auch den Holdout halten → nur als optionaler Versuch, nicht Voraussetzung für die nächsten Schritte
    - Laufzeit geprüft (2026-09-28, 20 Paare): schwankt stark (24–88 s für dieselbe Eingabe, wird mit der Zeit langsamer → vermutlich Wärmedrosselung). 8 statt 4 Threads langsamer (nur 4 echte Kerne); Paketgröße 4 statt 32 nicht zuverlässig schneller → nichts geändert
    - Falls der Reranker bei den Fachfragen hilft: kleineres Modell vergleichen (z. B. `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`), 63 s je Frage sind im Betrieb nicht zumutbar
  - **Vorab festgelegte Entscheidungsregel:** Ein Baustein kommt nur in die Endfassung, wenn er auf dem Holdout mindestens 2 Fragen mehr unter die Top 5 bringt oder bei gleichem Ergebnis schneller ist
  - [x] Siegervariante D ins Kommandozeilen-Programm (2026-09-28); angezeigt wird der Platz statt der RRF-Punktzahl
  - [ ] **Antworten messen** (Katalog, gleicher Prompt wie Lauf 2026-09-24 20:43 mit Regel „Voraussetzungen prüfen“)
    - D, 3 Läufe (`antworten_2026-09-28_173137/173856/174625`): **korrekt 0,87 in allen drei Läufen**, richtige Quelle 0,65–0,76, belegt 0,97–1,00, Suche richtig 0,82. Falsch jedes Mal dieselben 5 Fragen (9, 13, 18, 29, 30), alle mit Suche daneben. Liegt der richtige Abschnitt vor, ist die Antwort in allen drei Läufen zu 100 % korrekt
    - Streuung sitzt jetzt im **Zitieren**: richtiger Abschnitt vorhanden, aber nicht zitiert, z. B. 14 und 27 in allen drei Läufen, Lauf 3 zusätzlich 6, 11, 12, 15, 33
    - Vergleich ohne D, bisher **nur 1 Lauf** (2026-09-24 20:43): korrekt 0,78, falsch 1, 2, 6, 7, 8, 9, 18, 22. D behebt 1, 2 (Kaution), 6, 7, 8, 22 und verliert 13, 29, 30 (29, 30 = Fachfragen, bei denen D die Suche verschlechtert)
    - Die 2 geplanten Läufe ohne D sind am **Groq-Tageslimit** gescheitert (Lauf 1 ab Frage 21, Lauf 2 komplett; Dateien gelöscht). Das Anfragelimit war es nicht (noch 863 von 1.000 übrig), vermutlich das Tageslimit für Tokens: nach ≈ 3,5 Läufen an einem Tag erschöpft. Das Programm gibt jetzt die Fehlermeldung des Anbieters aus, wenn es aufgibt
    - [x] 2 Läufe ohne D (Katalog) nachgeholt (2026-09-30, `antworten_2026-09-30_124459/125209`, gleiches Sprachmodell, gleicher Prüfer, gleicher Prompt): **korrekt 0,82 in beiden**, richtige Quelle 0,74–0,79, belegt 0,97, Fach 1,00. Falsch jedes Mal 1, 2, 6, 7, 9, 18, 22 (8 aus dem Lauf vom 24.09. diesmal richtig)
      - **Vergleich über je 3 Läufe**, korrekt: ohne D 0,78 / 0,82 / 0,82 (Mittel 0,81 ≈ 30,7 von 38) · D 0,87 / 0,87 / 0,87 (33 von 38) → **D ≈ +2 Fragen**, die Spannweiten überlappen nicht
      - D behebt stabil 1, 2 (Kaution), 6 (Eigenbedarf), 7 (Kündigungsfrist), 22 (Kauf bricht nicht Miete), verliert stabil 13, 29, 30 (29, 30 = Fachfragen). Beide Seiten scheitern an 9 und 18 (Suche daneben)
      - Die Streuung der Antworten ist klein (±1 Frage); sie liegt fast nur beim Zitieren der Quelle, nicht bei der Richtigkeit
      - Die Suche allein ist auf dem Katalog gleich (0,82), die Antworten sind mit D trotzdem besser: D findet bei Alltagsfragen den richtigen Abschnitt, „ohne“ bei Fachfragen, und Alltagsfragen sind im Katalog in der Mehrzahl (28 gegen 6)
    - [x] Sinnvoller Zusatz: Antworten auf dem **Holdout** messen (D gegen ohne), denn nur dort unterscheidet sich die Suche deutlich (0,96 gegen 0,76); auf dem Katalog liegen beide bei 0,82. Je 3 Läufe, höchstens ≈ 3 Läufe pro Tag
      - [x] D, Lauf 1 (2026-09-30, `antworten_holdout_2026-09-30_125840`): **korrekt 0,77**, richtige Quelle 0,84, belegt 0,90, Suche richtig 0,96. Alltag 0,84, **außerhalb nur 0,40** (Katalog: 1,00)
      - [x] D, Lauf 2 und 3 (2026-10-01, `antworten_holdout_2026-10-01_113622/114238`): korrekt **0,83 / 0,80**, richtige Quelle 0,80 / 0,80, belegt 0,90 / 0,93, außerhalb 0,60 / 0,80
        - **D über 3 Läufe: korrekt 0,77 / 0,83 / 0,80** (Mittel 0,80 ≈ 24 von 30), Streuung ±1 Frage
        - In allen drei Läufen falsch: 104 (Heizkosten, außerhalb: leitet trotzdem eine Regel her), 113 (Wasserschaden: pauschal „ja“, Verschulden nicht geprüft), 126 (§ 573c liegt vor, Frist falsch bzw. gar nicht genannt). 130 (§ 541 auf Nachbarn übertragen) in Lauf 1 und 2
        - 118 (Parkett, § 538): Suche daneben, das Modell sagt richtig „nichts gefunden“ → vom Prüfer zu Recht „nicht korrekt“ (Kernaussage fehlt), also ein Suchfehler, kein Prüferfehler
        - 119 (Lauf 3): „höchstens 20 %“ und im selben Absatz „20 % überschreitet die Grenze“ → wie 126 ein Fehler beim Anwenden einer Zahl aus dem Gesetz, Kandidat für Schritt 4
      - [x] ohne, Lauf 1–3
        - Lauf 1 (2026-10-01, `antworten_holdout_2026-10-01_140108`): **korrekt 0,70**, richtige Quelle 0,76, belegt 0,80, Suche richtig 0,76, Alltag 0,64, **außerhalb 1,00** (D: 0,40 / 0,60 / 0,80). Ein erster Versuch brach ab Frage 120 wegen fehlender Internetverbindung ab (DNS-Fehler, nicht Groq-Limit) und wurde gelöscht
        - Falsch: 111, 112, 113, 114, 115, 118, 119, 126, 128 (111, 114, 118, 126: Suche daneben). Auffällig: Ohne D antwortet das Modell bei Fragen außerhalb der Daten richtig mit „nichts gefunden“, mit D nicht immer. Vermutung: D holt thematisch nähere Abschnitte (z. B. § 556a bei 104), die zum Antworten verleiten. Erst nach Lauf 2–3 bewerten
        - [x] Lauf 2 (2026-10-04, `antworten_holdout_2026-10-04_120332`): **korrekt 0,70**, richtige Quelle 0,72, belegt 0,83, Suche richtig 0,76, Alltag 0,68, außerhalb 0,80
          - Falsch: 102, 111, 112, 113, 114, 118, 119, 126, 128 → fast dieselbe Liste wie Lauf 1 (115 diesmal richtig, dafür 102 falsch: Hausmeister als umlagefähig erklärt statt „nichts gefunden“)
        - [x] Lauf 3: zweimal am 2026-10-04 an der **Internetverbindung** gescheitert (Fragen 102–105 DNS-Fehler; im zweiten Versuch 128–129 „Network is unreachable“/Zeitüberschreitung), beide Dateien nach der Regel verworfen. Der zweite Versuch hatte 28 von 30 bewertet: korrekt 19/28 (0,68), falsch 102, 111, 112, 113, 114, 118, 119, 126, 127 → nur als Hinweis, nicht gewertet
          - Gültiger Lauf 3 (2026-10-06, `antworten_holdout_2026-10-06_102204`, Ruhezustand per `systemd-inhibit` gesperrt, keine Netzwerkfehler): **korrekt 0,69 (20 von 29)**, richtige Quelle 0,72, belegt 0,90, Suche richtig 0,76, Alltag 0,64, außerhalb 1,00
          - Frage 103 (Grundsteuer, außerhalb) **unbewertet**: Antwort ist ein richtiges „nichts gefunden“, der Prüfer bestätigt das in seiner Begründung, liefert aber keinen gültigen Wert für „korrekt“ (→ `None`, zählt nicht mit). Lauf trotzdem behalten, weil vollständig (die Löschregel gilt für Abbrüche). Mit 103 als korrekt: 21 von 30 = 0,70
          - Falsch: 111, 112, 114, 115, 118, 119, 126, 128, 129 (113 diesmal richtig; neu 129: § 566 nicht gefunden, „nichts gefunden“)
        - **Endstand** (je 3 Läufe): ohne 0,70 / 0,70 / 0,69 (je ≈ 21 von 30) · D 0,77 / 0,83 / 0,80 (Mittel ≈ 24 von 30) → **D ≈ +3 Fragen**, die Spannweiten überlappen nicht (ohne 0,69–0,70, D 0,77–0,83). Außerhalb: ohne 1,00 / 0,80 / 1,00 (Lauf 3: 4 von 4 bewertet), D 0,40 / 0,60 / 0,80. **Entscheidung D bestätigt**
        - Zwischenstand (ohne 2 Läufe, D 3 Läufe): ohne 0,70 / 0,70 (21 von 30) · D 0,77 / 0,83 / 0,80 (≈ 24 von 30) → D ≈ +3 Fragen, Spannweiten überlappen bisher nicht. Außerhalb: ohne 1,00 / 0,80, D 0,40 / 0,60 / 0,80 → die Vermutung „D verleitet bei Fragen außerhalb zum Antworten“ wird schwächer, der Unterschied ist kleiner als nach Lauf 1
        - **Einzelauswertung je Frage** (2026-10-04, ergänzt um ohne Lauf 3 am 2026-10-06; je 3 Läufe; ✓ = korrekt):

          | Frage | Typ | D | ohne | Suche richtig (D / ohne) |
          |---|---|---|---|---|
          | 111, 112, 114 | Alltag | ✓✓✓ | ✗✗✗ | ja / nein |
          | 128 | Alltag | ✓✓✓ | ✗✗✗ | ja / ja |
          | 119 | Alltag | ✓✓✗ | ✗✗✗ | ja / ja |
          | 104 | außerhalb | ✗✗✗ | ✓✓✓ | – |
          | 130 | außerhalb | ✗✗✓ | ✓✓✓ | – |
          | 113 | Alltag | ✗✗✗ | ✗✗✓ | gleich |
          | 118, 126 | Alltag | ✗✗✗ | ✗✗✗ | gleich (118 in beiden nicht gefunden) |

          - **D hilft bei Alltagsfragen über die Suche:** Bei 111, 112, 114 findet nur D den Paragraphen, und die Antwort ist dann in jedem Lauf richtig, ohne D in keinem. Der Suchvorteil (Treffer@5 0,96 gegen 0,76) kommt also in den Antworten an
          - **D kostet bei Fragen außerhalb:** 104 (6 von 6 Läufen) und 130 (5 von 6): Mit D antwortet das Modell, ohne D sagt es „nichts gefunden“. Beruht nur auf 2 Fragen (5 außerhalb insgesamt)
          - **Netto ≈ +3 Fragen für D** (ohne ≈ 21/30 in allen drei Läufen, D 23–25). Lauf 3 hat das wie erwartet bestätigt
          - **D behebt nicht:** 118 (Suchfehler in beiden), 113 (Verschulden nicht geprüft) und 126 (Frist falsch) → Fehler beim Anwenden des Gesetzestexts, Thema für Schritt 4
          - Einschränkungen: nur 30 Fragen; Holdout schon für mehrere Entscheidungen benutzt
      - Beobachtungen aus Lauf 1 (Einzelfälle angesehen):
        - **Fragen außerhalb der Daten** (103 Grundsteuer, 104 Heizkosten nach Verbrauch/Fläche, 130 Nachbar parkt): Das Modell antwortet, statt „nichts gefunden“ zu sagen. 103 und 104 streifen § 556a (Umlage von Betriebskosten), die eigentliche Regel steht aber in der BetrKV bzw. Heizkostenverordnung. Die Holdout-Fragen außerhalb liegen also näher am Thema als die im Katalog → schwerer. Weiterer Grund, die BetrKV aufzunehmen (Etappe 5)
        - 130: Das Modell überträgt § 541 (Anspruch des Vermieters gegen den Mieter) auf einen Nachbarn → genau der Fall, den die Prompt-Regel „Voraussetzungen prüfen“ verhindern soll. Der Prüfer behauptet zusätzlich, § 541 fehle in den Abschnitten; das stimmt nicht (war Platz 4) → **Fehler des Prüfers** bei „belegt“
        - **126 (§ 573c): „etwa zwei Monate“** statt knapp drei, obwohl der Gesetzestext richtig zitiert wird. Derselbe Rechenfehler wie Katalog-Frage 7 (ohne D) → systematischer Fehler beim Umrechnen der Frist, Kandidat für eine Prompt-Regel oder für den Prüfer mit Einzelaussagen (Schritt 4)

**Statistik: Welche Fragen kommen im Mietrecht am häufigsten vor?** (Deutscher Mieterbund)
- Beratungsthemen der Mietervereine 2023 (≈ 1 Mio. Beratungen): Betriebskosten inkl. Heizkosten 37,0 % · Wohnungsmängel 18,2 % · allg. Vertragsangelegenheiten 12,4 % · Mieterhöhung (Vergleichsmiete) 9,2 % · Mietkaution 5,0 % · Kündigung durch Vermieter 4,9 % · Kündigung durch Mieter 2,9 % · Schönheitsreparaturen 2,5 % · Modernisierung 1,9 % · Umwandlung/Eigentümerwechsel 0,7 %. Reihenfolge seit Jahren stabil (2022: Betriebskosten 41,7 %, Mängel 17,0 %)
- Streitgegenstände vor Gericht 2025: Vertragsverletzungen 28,4 % · Mieterhöhung 21,8 % · Betriebskosten 16,4 % · Mietkaution 15,7 % · Eigenbedarf 6,8 % · fristlose Kündigung 4,9 % · ordentliche Kündigung 1,3 %. Beratungen wegen Eigenbedarf laut DMB in den letzten Jahren +30–50 %
- **Folgerung:** Das häufigste Thema liegt großteils außerhalb unserer Daten: Umlagefähige Kosten regelt die Betriebskostenverordnung (BetrKV), die Verteilung der Heizkosten die Heizkostenverordnung, im BGB stehen nur Rahmenregeln (z. B. Abrechnungsfrist § 556 Abs. 3). Schönheitsreparaturen regelt fast nur die Rechtsprechung (BGH). → Kandidat für Etappe 5: BetrKV aufnehmen
- Quellen: [DMB-Statistik 2023](https://mieterbund.de/aktuelles/meldungen/deutscher-mieterbund-legt-beratungs-und-prozessstatistik-2023-vor/), [DMB-Prozessstatistik 2025 (12.01.2026)](https://mieterbund.de/aktuelles/meldungen/deutscher-mieterbund-legt-prozess-statistik-2025-vor/), [DMB-Statistik 2022](https://mieterbund.de/aktuelles/meldungen/deutscher-mieterbund-legt-beratungs-und-prozessstatistik-2022-vor/) (abgerufen 2026-09-26)
- [x] **Schritt 3: Reranker** (z. B. `BAAI/bge-reranker-v2-m3`, lokal): in Schritt 2b, Stufe 2 erledigt; verworfen (siehe dort). § 550 wird zwar seltener, die Treffer auf dem Holdout aber schlechter
- [ ] **Schritt 4: Prüfer mit Einzelaussagen** (Claim Decomposition); Erfolg = erkennt Fälle 7, 8, 22 in `abgleich_claude.json`
  - Begonnen 2026-10-06. Gebaut: `EINZELAUSSAGEN_PROMPT` und `pruefe(..., einzelaussagen=True)` in `evaluation.py`. Der Prüfer zerlegt die Antwort in Aussagen (auch Fristen, Zahlen, Rechnungen, Schlussfolgerungen ohne Quelle), nennt je Aussage Abschnitt und **wörtliches Zitat** und urteilt „belegt“ nur, wenn die Aussage mit allen Voraussetzungen aus der Stelle folgt. „belegt“ für die ganze Antwort **rechnet der Code aus** (alle Aussagen belegt; keine Aussagen = belegt), nicht das Modell. Zusätzlich prüft der Code, ob das Zitat wirklich im Abschnitt steht (`zitat_gefunden`, nur zum Nachlesen, ändert das Urteil nicht). „korrekt“ wird in derselben Anfrage mit der bisherigen Regel beurteilt (eine Anfrage je Antwort, wegen des Groq-Limits)
  - Messwerkzeug: `python -m rag_projekt.abgleich nachpruefen evaluation/abgleich_claude.json [N]` bewertet die 12 Antworten des Abgleich-Laufs (`antworten_2026-09-24_1700`) N-mal neu, **abwechselnd** mit bisherigem und neuem Prüfer (gleiches Prüfer-Modell `qwen/qwen3.8-27b`), und vergleicht mit der Referenz. Die Abschnitte werden aus ihren Namen wiederhergestellt (geprüft: alle vorhanden). 4 neue Tests (97 gesamt)
  - Der Prompt nennt bewusst keinen der bekannten Fälle (§ 550, 8 Monate, § 566a), sondern nur allgemeine Regeln
  - **Vorab festgelegte Regel** (Referenz `abgleich_claude.json`: 9 belegt, 3 nicht belegt = 7, 8, 22), je Prüfer 3 Läufe: Der neue Prüfer wird übernommen, wenn
    1. jeder der Fälle 7, 8 und 22 in **mindestens 2 von 3 Läufen** „nicht belegt“ erhält,
    2. von den 9 laut Referenz belegten Antworten im Mittel **höchstens 1** fälschlich „nicht belegt“ erhält und
    3. die Übereinstimmung bei „korrekt“ im Mittel **höchstens 1 Antwort** schlechter ist als beim bisherigen Prüfer
  - **Einschränkung, schon vorab:** Die 12 Antworten und ihre Fehler waren beim Schreiben des Prompts bekannt, die Referenz stammt von Claude (nicht blind) und nicht von einem Menschen. Ein bestandener Test zeigt, dass der Ansatz die bekannten Fälle findet. Für einen unabhängigen Beleg bräuchte es neue, von Hand bewertete Antworten. Die menschliche Bewertung (`abgleich.json`, 5 Antworten mit „belegt“) wird nur zur Information mit ausgewertet
  - **Ergebnis** (2026-10-06, `pruefer_abgleich_2026-10-06_104813`), alle 3 Läufe je Prüfer **identisch**:

    | Prüfer | korrekt (Claude) | belegt (Claude) | als nicht belegt erkannt | Fehlalarme | belegt (Mensch, 5 Antworten) |
    |---|---|---|---|---|---|
    | bisher | 100 % | 75 % | keine | 0 | 40 % |
    | Einzelaussagen | 100 % | **92 %** | **7, 22** (3 von 3 Läufen) | 0 | **80 %** |
    - Regel 1 **nicht erfüllt**: Fall 8 in 0 von 3 Läufen erkannt. Regel 2 erfüllt (0 Fehlalarme), Regel 3 erfüllt (korrekt unverändert 100 %)
    - **Entscheidung nach der Regel: nicht übernommen.** Der bisherige Prüfer bleibt Standard; `einzelaussagen=True` bleibt im Code
    - **Warum Fall 8 durchrutscht:** Der Prüfer zerlegt die Antwort richtig, zitiert sogar die passenden Sätze aus § 573c (wörtlich vorhanden) und hält „bei neun Jahren beträgt die Frist damit 8 Monate“ trotzdem für belegt. Er macht also **denselben Rechenfehler** wie das antwortende Modell (Grundfrist als zwei statt knapp drei Monate). Ein Prüfer, der die Frist selbst nicht richtig rechnen kann, kann sie auch nicht prüfen → Rechenfehler brauchen einen anderen Ansatz (z. B. die Erläuterung zu § 573c oder eine feste Fristberechnung im Code), nicht einen anderen Prompt
    - 7 und 22 (Voraussetzung weggelassen bzw. Paragraph überdehnt) erkennt der neue Prüfer stabil; genau das konnte der bisherige nie. Gegenüber dem Menschen bleibt nur Fall 2 strittig (Auslegungsfrage, siehe Etappe 3). Die Fehlerart „Rechnung“ deckte der Mensch selbst nicht auf (8 als belegt bewertet)
    - Zitate des Prüfers: 68 von 81 stehen wörtlich in den Abschnitten (die übrigen meist gekürzt oder leicht umformuliert)
    - **Hinweis:** Die Regel nachträglich zu lockern (z. B. „2 von 3 Fällen“) wäre genau die Anpassung an die Daten, die die Vorab-Regel verhindern soll. Wird der Prüfer trotzdem gewünscht, dann als neue Entscheidung mit eigener, neuer Prüfung (neue, von Hand bewertete Antworten)
- **Ideen zum Korrigieren der Fehlantworten** (2026-10-06, aus den in allen D-Läufen falschen Fragen):
  - A. **Fehlende Teile des Paragraphen**: 412 bekam nur § 559 Abs. 3a, die 8-%-Regel steht in „Abs. 1–3“ (17 von 105 Paragraphen sind geteilt) → übrige Teile eines gefundenen Paragraphen mitgeben
    - [ ] Gebaut 2026-10-06 (mit dem Nutzer entschieden): `ergaenze_paragraphen` in `antwort.py`, Schalter `beantworte(..., ganze_paragraphen=True)` und `--ganze-paragraphen` im Mess-Skript. Die **Suche bleibt unverändert**; danach kommt an die Stelle jedes Teils eines nach **Absätzen** geteilten Paragraphen der ganze Paragraph (alle Teile in Gesetzesreihenfolge), weitere Teile desselben Paragraphen fallen weg. Nach **Nummern** geteilte Abschnitte (BetrKV § 2, 17 Teile, 1.104 Wörter) bleiben einzeln. Es kommen keine neuen Paragraphen dazu → „Suche richtig“ ändert sich nicht. 1 neuer Test (98 gesamt)
      - Ohne Groq gezählt (D, BGB): betroffen **20 von 30** frischen Fragen und 22 von 30 Holdout-Fragen (viel häufiger als erwartet: §§ 558, 569, 543 usw. sind oft unter den Treffern). Eingabe im Median 537 → 719 Wörter (frisch), höchstens 1.496. 412 bekommt jetzt § 559 Abs. 1–3
      - **Vorab festgelegte Regel:** 3 Läufe auf `mietrecht_frisch.json` (D, `--quellen bgb`, Prompt standard, gleiches Sprachmodell und Prüfer) mit `--ganze-paragraphen`. Vergleich mit den 3 vorhandenen Standard-Läufen vom 2026-10-02/03 (beantwortbar Mittel 21,33 von 26, außerhalb 3,33 von 4). Übernommen, wenn beantwortbar im Mittel **mindestens 22,33** (+1 Frage) **und** außerhalb im Mittel **mindestens 2,33** (höchstens −1)
      - **Einschränkungen:** Die Vergleichsläufe sind einige Tage alt (nicht abwechselnd gemessen, Tagesschwankungen des Anbieters möglich). Die Fehler auf diesem Fragensatz (409, 412, 426) waren beim Bau bekannt; die Ergänzung wurde aber allgemein gebaut, nicht für einzelne Fragen. Ein Beleg an neuen Fragen bleibt nötig
      - Befehl: `.venv/bin/python -m rag_projekt.evaluation antworten --beispielfragen --ganze-paragraphen --fragen evaluation/mietrecht_frisch.json`
      - Lauf 1, erster Versuch (2026-10-06): ab Frage 425 abgebrochen, **Tageslimit des Prüfer-Modells** (`qwen/qwen3.8-27b`: 200.000 Tokens/Tag, gleitendes Fenster; der Prüfer-Abgleich mit 72 Bewertungen hatte es am selben Tag großteils verbraucht) → Datei nach der Regel gelöscht. Nur als Hinweis (24 Fragen bewertet, alle beantwortbar): korrekt 19/24; **412 jetzt korrekt** (8-%-Regel genannt); falsch 406 (sagt jetzt „nichts gefunden“, obwohl § 573c vorlag), 409, 415, 419, 423
      - **Merke:** Prüfer-Abgleich und Antwort-Läufe teilen sich das Tageslimit des Prüfers. Nicht am selben Tag
      - [x] Lauf 1 (2026-10-08, `antworten_mietrecht_frisch_2026-10-08_201007.json`, vollständig): beantwortbar **22 von 26**, außerhalb **4 von 4**. Falsch 406 („nichts gefunden“, obwohl § 573c vorlag), 409 (Schonfrist fehlt), 426 (Zwei-Jahres-Ausnahme fehlt). **412 korrekt** (in allen 3 Vergleichsläufen falsch). Frage 423 **unbewertet** (Prüfer liefert keinen Wert, wie 103 im Holdout) → zählt nicht mit; Lauf behalten, weil vollständig. Inhaltlich vermischt die Antwort zu 423 „Kenntnis bei Vertragsschluss“ mit „Vorbehalt bei Annahme“ und lässt die grobe Fahrlässigkeit weg, wäre also eher falsch (in den Vergleichsläufen 1 von 3 korrekt)
      - [x] Lauf 2 (2026-10-08, `antworten_mietrecht_frisch_2026-10-08_205457.json`, vollständig, alle 30 bewertet): beantwortbar **23 von 26**, außerhalb **4 von 4**. Falsch 415 (Partner ohne Trauschein nicht unter § 563 Abs. 2 – neu), 423 (vermischt Vertragsschluss/Annahme, wie in Lauf 1 vermutet), 426 (Zwei-Jahres-Ausnahme fehlt). 412 wieder korrekt, 406 und 409 diesmal korrekt. Stand nach 2 Läufen: Lauf 3 braucht beantwortbar **mindestens 22** (22 + 23 + x ≥ 67); außerhalb ist schon sicher erfüllt (8 + x ≥ 7)
      - [x] Lauf 3 (2026-10-10, `antworten_mietrecht_frisch_2026-10-10_105810.json`, zweiter Versuch, vollständig, alle 30 bewertet): beantwortbar **22 von 26**, außerhalb **3 von 4**. Falsch 405 (15-Monats-Sperrfrist fehlt – neu), 406 („nichts gefunden“, wie Lauf 1), 409 (Schonfrist fehlt), 426 (Zwei-Jahres-Ausnahme fehlt); außerhalb 428 (Nachbar, beruft sich auf § 541). 412 in allen 3 Läufen korrekt
        - Erster Versuch (2026-10-10): **unvollständig**, 4 Fragen (412, 413, 416, 419) ohne Antwort, weil das Antwortmodell nach 4 Versuchen am **Minutenlimit** aufgab (längere Eingaben durch ganze Paragraphen) → Datei nach der Regel gelöscht. Nur als Hinweis: von 22 bewerteten beantwortbaren Fragen 17 korrekt (falsch 409, 415, 422, 423, 426), außerhalb 4/4; selbst mit allen 4 fehlenden korrekt wären es nur 21 < 22. `MAX_VERSUCHE` in `llm/__init__.py` von 4 auf 8 erhöht (ändert nur das Warten, nicht die Antworten)
      - **Ergebnis nach der Regel: übernommen, aber denkbar knapp.** beantwortbar Mittel (22 + 23 + 22) / 3 = **22,33** (Grenze 22,33, genau erreicht; Vergleich 21,33), außerhalb Mittel **3,67** (Grenze 2,33; Vergleich 3,33). Der verworfene erste Versuch von Lauf 3 hätte die Grenze verfehlt (höchstens 21) → der Vorteil von ≈ +1 Frage liegt im Bereich der Streuung zwischen Läufen. Sicher ist nur 412 (3/3 statt 0/3 korrekt); 406/409/426 bleiben Fehler, die A nicht löst (→ B, C). Kosten: Eingabe im Median ≈ +180 Wörter, häufiger Minutenlimit
      - [x] Als Standard eingeschaltet (2026-10-10, mit dem Nutzer entschieden): Kommandozeile und Weboberfläche rufen `beantworte(..., ganze_paragraphen=True)` auf; `beantworte` und das Mess-Skript bleiben standardmäßig aus (Vergleichbarkeit, Schalter `--ganze-paragraphen`). README ergänzt (Baustein + Tabelle mit Hinweis auf die knappe Grenze)
  - B. **Frist falsch umgerechnet** (126, 406, Katalog 7 und 8): „zum Ablauf des übernächsten Monats“ → „zwei Monate“; Verlängerung nach Wohndauer fälschlich auf Mieter angewendet → Erläuterung zu § 573c (Erläuterungsregister) oder feste Berechnung
  - C. **Voraussetzung/Ausnahme weggelassen oder falsch gelesen** (113 Verschulden, 119 20-%-Grenze, 409 Schonfrist, 426 Zwei-Jahres-Ausnahme) → Selbstprüfung der Antwort vor der Ausgabe (Verify-and-Revise); deckt falsche Aussagen ab, weggelassene Ausnahmen nur mit Zusatzfrage
    - [ ] Bauplan (2026-10-10, mit dem Nutzer entschieden): nach der ersten Antwort eine **zweite Anfrage an dasselbe Sprachmodell** mit Abschnitten, Frage und Entwurf. Auftrag: (1) jede Aussage am Gesetzestext prüfen (steht sie dort, passt sie auf den Fall), (2) **Zusatzfrage** für Weggelassenes: Gibt es in den verwendeten Abschnitten Ausnahmen, Voraussetzungen, Fristen oder Grenzen, die für den Fall wichtig sind und fehlen? (3) Behauptet der Entwurf „nichts gefunden“, prüfen, ob das stimmt. Ausgabe: nur die endgültige Antwort, gleiche Regeln wie der normale Prompt; ist nichts zu verbessern, den Entwurf unverändert. Schalter `beantworte(..., selbstpruefung=True)` und `--selbstpruefung` im Mess-Skript; der Entwurf wird in der Ergebnisdatei mitgespeichert (Feld `entwurf`), damit man sieht, was die Prüfung geändert hat
      - **Vorab festgelegte Regel:** 3 Läufe auf `mietrecht_frisch.json` (D, `--quellen bgb`, Prompt standard, **mit** `--ganze-paragraphen`, gleiches Sprachmodell und Prüfer) mit `--selbstpruefung`. Vergleich mit den 3 Läufen von Idee A (beantwortbar Mittel 22,33 von 26, außerhalb 3,67 von 4). Übernommen, wenn beantwortbar im Mittel **mindestens 23,33** (+1 Frage) **und** außerhalb im Mittel **mindestens 2,67** (höchstens −1). Ein Lauf ist nur gültig, wenn alle 30 Fragen eine Antwort haben (sonst löschen und wiederholen)
      - **Einschränkungen:** Die Fehlerart (weggelassene Ausnahmen bei 409, 426) war beim Bau bekannt und steht als Zusatzfrage im Prompt, allgemein formuliert, ohne einzelne Paragraphen. Die Vergleichsläufe sind von 2026-10-08/10. Doppelte Anfragen je Frage → doppelte Wartezeit und Tokens; Groq-Tageslimit reicht für **höchstens ≈ 1–2 Läufe pro Tag**. Ein Beleg an neuen Fragen (z. B. Holdout) bleibt nötig
      - Gebaut 2026-10-10: `SELBSTPRUEFUNG` (Zusatz zum System-Prompt) und `baue_pruefnachricht` in `antwort.py`, `Antwort.entwurf`; Mess-Skript speichert Entwurf und Zusatz-Prompt mit. 2 neue Tests (100 gesamt). **Nicht** in Kommandozeile/Web eingeschaltet (erst nach der Messung)
      - Probe ohne Prüfer (3 Fragen, nur zum Prüfen der Ausgabeform, zählt nicht): 426 ergänzt jetzt die Zwei-Jahres-Ausnahme; 409 streicht die falsche Behauptung „vorher Abmahnung nötig“ (§ 543 Abs. 3 Nr. 3), die Schonfrist fehlt aber weiter; 428 (außerhalb) bleibt „nichts gefunden“. Ausgabe sauber, ohne Vorbemerkung
      - Befehl: `.venv/bin/python -m rag_projekt.evaluation antworten --beispielfragen --ganze-paragraphen --selbstpruefung --fragen evaluation/mietrecht_frisch.json`
      - [x] Lauf 1 · [ ] Lauf 2 · [ ] Lauf 3 (höchstens 1–2 je Tag, nicht am Tag eines Prüfer-Abgleichs)
      - Lauf 1 (2026-10-13, `antworten_mietrecht_frisch_2026-10-13_211503`): beantwortbar **24/26**, außerhalb **4/4**, gültig (alle 30 beantwortet). Die Selbstprüfung hat 23 von 30 Entwürfen verändert. Falsch: 409 (Schonfrist fehlt weiter), 423 (Ausschluss an fehlenden Vorbehalt bei Vertragsschluss geknüpft; Prüfer: § 536b nicht unter den Abschnitten). 426 jetzt korrekt. Viele Wartezeiten am Minutenlimit, aber kein Abbruch
  - D. **Suchfehler** (118 § 538, 129 § 566) → z. B. `bge-m3`, braucht neue Fragen

- [ ] Varianten vergleichen: Abschnittsgrößen, Embedding-Modelle, Anzahl der Treffer
- [x] Hybride Suche: Embeddings + Stichwortsuche (BM25). Achtung: hilft bei exakten Fachbegriffen und §-Nummern, **nicht** bei Synonymen (Kaution ≠ Mietsicherheit) → **gemessen und verworfen** (2026-09-30)
  - Anlass (2026-09-30): „Grundsteuer auf Mieter umlegen – geht das?“ findet BetrKV § 2 Nr. 1 über den Text nur auf Platz 100, obwohl der Abschnitt ein Satz mit „Grundsteuer“ ist
  - Plan: BM25 selbst geschrieben (≈ 30 Zeilen NumPy, keine neue Abhängigkeit) über „Quelle Titel + Text“ jedes Abschnitts, Wörter klein geschrieben, keine Stoppwortliste, keine Grundformen. BM25-Rangliste als **dritte Liste in die bestehende RRF** (Text, Beispielfragen, BM25)
  - **Vorab festgelegt, nichts wird eingestellt:** k1 = 1,5, b = 0,75 (Standardwerte, Robertson u. a.), RRF k = 60 wie bisher
  - **Vorab festgelegte Regel:** Weil nichts eingestellt wird, zählen alle vier Fragensätze als Prüfstein (Katalog 34, Holdout 25, Nebenkosten 20, Nebenkosten 2 14 = 93 Fragen), jeweils mit D und `--quellen alle`. BM25 wird übernommen, wenn es insgesamt **mindestens 2 Fragen mehr** unter die Top 5 bringt **und kein Fragensatz mehr als 1 Frage verliert**. (Die alte Holdout-Regel „+2“ ist nicht erfüllbar: 24 von 25 schon gefunden)
  - Gebaut: `bm25.py` (eigene Umsetzung, 4 Tests), `Suche(stichwortsuche=True)`, Mess-Skript `--stichwortsuche`. RRF in `suche.py` dafür allgemein für beliebig viele Ranglisten geschrieben (`_rrf`). **Gegenprobe:** D ohne BM25 liefert danach auf allen vier Fragensätzen Frage für Frage dieselben Plätze und Top 5 wie vorher
  - **Ergebnis** (D, `--quellen alle`), Treffer@5 als Anzahl / MRR:

    | Fragensatz | ohne BM25 | mit BM25 |
    |---|---|---|
    | Katalog (34) | 28 / 0,67 | 27 / 0,59 |
    | Holdout (25) | 24 / 0,77 | **19** / 0,64 |
    | Nebenkosten (20) | 18 / 0,79 | 17 / 0,66 |
    | Nebenkosten 2 (14) | 11 / 0,65 | 11 / 0,50 |
    | **gesamt (93)** | **81** | **74** |
  - **Entscheidung nach der Regel: verworfen** (−7 Fragen, Holdout −5, Treffer@1 überall schlechter). Code bleibt, standardmäßig aus (wie der Reranker)
  - Gewonnen: 303 Grundsteuer (nicht unter 10 → 5), 205 Verwaltungskosten (8 → 3), 315 Mietminderung Aufzug (10 → 4), 13 Modernisierung (8 → 5). Verloren u. a. 129 Hausverkauf, 126 Kündigungsfrist, 112 Fenster (alle aus den Top 5 gefallen), 23 und 28 (Platz 1 → 7 bzw. 9)
  - **Ursache (Einzelfälle angesehen):** BM25 braucht gleiche Wörter in Frage und Text, und genau die fehlen bei Laienfragen. 129 „Haus verkauft, gilt mein Mietvertrag“: Das Gesetz sagt „veräußert“, übrig bleiben Füllwörter („oder“, „gilt“) → § 577 auf Platz 1, § 566 auf Platz 126. 126 „wie schnell komme ich aus meinem Mietvertrag raus“: „Mietvertrag“ ist im Gesetz selten (meist „Mietverhältnis“), bekommt daher hohes Gewicht und zieht falsche Abschnitte nach vorn (§ 573c Platz 111). Die dritte Rangliste verwässert dann in der RRF die guten Plätze der Vektorsuche
  - Ideen, **nicht** gemessen (bräuchten wieder neue Fragen): BM25 über die Beispielfragen statt über den Gesetzestext (Laiensprache auf beiden Seiten); BM25 nur als Zusatz, wenn ein seltenes Wort exakt vorkommt; Stoppwortliste
  - Ergebnisdateien mit BM25: `suche_2026-09-30_171618`, `suche_holdout_2026-09-30_171713`, `suche_nebenkosten_2026-09-30_171806`, `suche_nebenkosten_2_2026-09-30_171856`
- [ ] Frage vor der Suche vom Sprachmodell in Gesetzessprache umformulieren lassen
- [ ] Stärkere Embedding-Modelle vergleichen (z. B. `BAAI/bge-m3`)
- [x] **Gliederung voranstellen** → verworfen (2026-10-01) („Contextual Retrieval“, Anthropic 2024; hier ohne Sprachmodell, weil das XML die Gliederung mitliefert), begonnen 2026-10-01
  - Anlass: Recherche zu ähnlichen Systemen (2026-10-01). Ziel sind Abschnitte, deren Text das Thema schlecht trifft (Fachfragen 29, 30; 118 Parkett/§ 538; Grundsteuer)
  - **Vorab festgelegt, nichts wird eingestellt:** Der Loader liest die Gliederungseinheiten (`gliederungskennzahl`, 3 Ziffern je Ebene) und gibt jedem Paragraphen die Titel seiner Ebenen mit, verbunden mit „ › “, ohne Bezeichnungen wie „Kapitel 5“ (Nummern tragen keine Bedeutung). Ebenen, die **alle** geladenen Paragraphen eines Gesetzes gemeinsam haben (Buch 2 › Abschnitt 8 › Titel 5 „Mietvertrag, Pachtvertrag“), werden weggelassen, weil sie nichts unterscheiden. Die Gliederung kommt als eigene Zeile in den eingebetteten Text, nur in die Text-Rangliste; Beispielfragen, Prompt und Prüfer bleiben unverändert. BetrKV hat keine Gliederung
  - **Vorab festgelegte Regel** (wie bei BM25, weil nichts eingestellt wird): alle vier Fragensätze mit D und `--quellen alle` (93 Fragen). Übernommen, wenn insgesamt **mindestens 2 Fragen mehr** unter die Top 5 und **kein Fragensatz mehr als 1 Frage verliert**
  - Hinweis: Der Holdout wurde schon für fünf Entscheidungen benutzt und ist nicht mehr ganz unabhängig. Fällt das Ergebnis knapp aus, vor der Übernahme an einem frischen Fragensatz prüfen
  - Gebaut: `Dokument.gliederung`, Loader liest `gliederungseinheit` (gemeinsame Ebenen weg, z. B. § 573c → „Mietverhältnisse über Wohnraum › Beendigung des Mietverhältnisses › Mietverhältnisse auf unbestimmte Zeit“), Zerleger gibt sie weiter, `Suche(gliederung=True)`, Mess-Skript `--gliederung`. 5 neue Tests (92 gesamt). **Gegenprobe:** ohne Schalter auf allen vier Fragensätzen Frage für Frage dieselben Plätze und Top 5 wie am 2026-09-30
  - **Ergebnis** (D, `--quellen alle`), Treffer@5 als Anzahl / Treffer@1 / MRR:

    | Fragensatz | ohne Gliederung | mit Gliederung |
    |---|---|---|
    | Katalog (34) | 28 / 0,53 / 0,67 | **31** / 0,50 / 0,65 |
    | Holdout (25) | 24 / 0,68 / 0,77 | 23 / 0,64 / 0,75 |
    | Nebenkosten (20) | 18 / 0,75 / 0,79 | 18 / 0,75 / 0,80 |
    | Nebenkosten 2 (14) | 11 / 0,50 / 0,65 | 11 / 0,50 / 0,64 |
    | **gesamt (93)** | **81** | **83** |
  - Gewonnen (Top 5): Katalog 9 WhatsApp-Kündigung (6 → 5), 13 Modernisierung ankündigen (8 → 4), 22 Haus verkauft (6 → 3). Verloren: Holdout 112 Fenster schon beim Einzug undicht (5 → 9). Weitere Verschiebungen innerhalb der Top 5 in beide Richtungen (z. B. 114 Schimmel 5 → 2, Katalog 4 Handwerker 2 → 4, 28 befristeter Vertrag 1 → 3); außerhalb der Top 5: 18 Untervermietung 10 → nicht unter 10
  - **Nach der Regel formal erfüllt** (+2 genau an der Grenze, kein Satz verliert mehr als 1). **Aber knapp:** Der Gewinn kommt nur aus dem Katalog (am längsten benutzt), der Holdout verliert 1, Treffer@1 und MRR sinken auf 3 von 4 Sätzen. Nach dem Hinweis oben → **noch nicht übernommen**, Schalter bleibt aus; erst an einem frischen Fragensatz prüfen
  - [x] **Prüfung an frischen Fragen** (mit dem Nutzer entschieden 2026-10-01): `evaluation/mietrecht_frisch.json`, ≈ 30 Fragen (≈ 22 Alltag, 4 Fach, 4 außerhalb), IDs ab 401, von einem **frischen Subagenten**, der nur den Gesetzestext BGB §§ 535–580a sieht (ohne Gliederung, ohne Beispielfragen, Plan, Code, alte Fragen). Wie bei `nebenkosten_2`: erst Fragen aus dem Alltag entwerfen, dann Gesetz lesen und zuordnen, danach Fragen nicht mehr ändern. Claude prüft nur die Zuordnungen und committet die Datei **vor** der ersten Messung
    - Erstellt 2026-10-01: Entwurf 34 Fragen (`evaluation/mietrecht_frisch_entwurf.txt`, gespeichert vor dem Lesen des Gesetzes), 30 übrig: 22 Alltag, 4 Fach, 4 außerhalb. Gestrichen: Kaution-Rückzahlungsfrist, Katze, Schönheitsreparaturen (Gesetz beantwortet sie nicht), 1 zufällig (§ 574). Umgestuft: Betreten der Wohnung → außerhalb, Mietspiegel → Alltag (§§ 558c, 558d). Zuordnungen von Claude am Gesetzestext geprüft, alle übernommen. Anmerkungen: 427 (Betreten) streift § 555a; einige Themen gleichen Katalog-Fragen (WhatsApp, Hausverkauf, Untervermietung), die Formulierungen sind neu
    - **Vorab festgelegte Regel:** Gliederung wird übernommen, wenn sie auf `mietrecht_frisch` (D, `--quellen alle`) bei Treffer@5 **nicht schlechter** ist als ohne. Sonst bleibt sie aus. Die Fragen dienen danach auch als neuer Prüfstein für die übrigen Vorschläge
    - **Ergebnis** (D, `--quellen alle`, 26 messbare Fragen), Treffer@5 als Anzahl / Treffer@1 / MRR: **ohne 26 / 0,69 / 0,77 · mit Gliederung 23 / 0,58 / 0,70**
      - Mit Gliederung schlechter: 405 Mieterhöhung Sperrfrist (5 → 6), 420 Abnutzung § 538 (4 → 6), 425 Kaution bei Verkauf § 566a (5 → 6) fallen aus den Top 5; 404 (1 → 3), 416 (2 → 4), 410 und 421 (1 → 2) rutschen ab. Besser nur 402 Handwerker selbst holen (5 → 2)
    - **Entscheidung nach der Regel: verworfen** (−3 Fragen auf den frischen Fragen). Code bleibt, Schalter `--gliederung` standardmäßig aus (wie Reranker und BM25)
    - Deutung: Der Gewinn auf dem Katalog (+3) hat sich nicht übertragen; die Vorsicht beim knappen Ergebnis war berechtigt. Vermutung (nicht geprüft): Die Gliederungstitel sind für viele Abschnitte gleich („Mietverhältnisse über Wohnraum › Die Miete › Regelungen über die Miethöhe“) und machen Nachbarn ähnlicher, statt sie zu unterscheiden
    - **Hinweis für später:** Ohne Gliederung findet D auf den frischen Fragen **alle 26** unter den Top 5. Bei Treffer@5 kann dieser Fragensatz also nur Verschlechterungen zeigen; für Verbesserungen auf Treffer@1 (0,69) und MRR achten
    - Ergebnisdateien: `suche_mietrecht_frisch_2026-10-01_151007` (ohne), `…151024` (mit)
  - Ergebnisdateien: ohne `suche_2026-10-01_140731`, `suche_holdout_2026-10-01_140904`, `suche_nebenkosten_2026-10-01_140939`, `suche_nebenkosten_2_2026-10-01_141014`; mit `suche_2026-10-01_140846`, `suche_holdout_2026-10-01_140922`, `suche_nebenkosten_2026-10-01_140956`, `suche_nebenkosten_2_2026-10-01_141031`
- **Weitere Vorschläge aus der Recherche (2026-10-01), noch nicht gemessen:**
  - [ ] „Nichts gefunden“ zuverlässiger erkennen: Schwellenwert für die Ähnlichkeit (am Katalog festlegen) oder eigener Prüfschritt vor der Antwort. Anlass: Holdout „außerhalb“ mit D nur 0,40–0,80
    - **Stufe 1: Schwellenwert** (begonnen 2026-10-01, ohne Groq). Liegt die Ähnlichkeit unter der Schwelle, antwortet das System ohne Sprachmodell „In den Gesetzesabschnitten habe ich dazu nichts gefunden“
    - **Vorab festgelegt:** Die RRF-Punktzahl von D hängt nur an Plätzen und taugt nicht als Maß. Kandidaten sind daher zwei Kosinus-Werte: (a) bester Wert Frage ↔ Abschnittstext, (b) bester Wert Frage ↔ Beispielfrage. Alles mit D und `--quellen alle`
    - **Festlegen nur am Katalog** (34 beantwortbar, 4 außerhalb): Schwelle je Signal = niedrigster Wert einer beantwortbaren Katalogfrage (abgelehnt wird, was darunter liegt; also keine beantwortbare Katalogfrage abgelehnt). Gewählt wird das Signal, das damit mehr Katalog-Fragen außerhalb erkennt; bei Gleichstand das mit dem größeren Abstand. Schwelle und Signal werden committet, **bevor** die anderen Fragensätze ausgewertet werden
    - **Prüfen an** Holdout, Nebenkosten, Nebenkosten 2, frische Fragen: 12 außerhalb (104, 127, 130, 221–224, 314, 427–430), 85 beantwortbar. Holdout 102 (Hausmeister) und 103 (Grundsteuer) zählen nicht: mit BetrKV sind sie beantwortbar, haben aber keine erwarteten Abschnitte
    - **Vorab festgelegte Regel:** Übernommen, wenn auf den Prüf-Fragensätzen **höchstens 1 beantwortbare Frage** fälschlich abgelehnt wird **und** mindestens 2 Fragen außerhalb mehr erkannt als beantwortbare abgelehnt werden. Erst danach Stufe 2 (Antworten mit Groq messen) bzw. eigener Prüfschritt
    - Gebaut: `Suche.letzte_naehe` (bester Kosinus je Rangliste), Mess-Skript `naehe` (speichert die Werte je Frage, auch außerhalb)
    - **Katalog** (`naehe_2026-10-01_162201`): Text: beantwortbar ab 0,806 (19 Balkonkraftwerk), außerhalb 0,813–0,831 → **0 von 4 erkannt**. Beispielfrage: beantwortbar ab 0,869 (19), außerhalb 0,873–0,919 → **0 von 4**. Gleichstand → Text (Abstand −0,025 gegen −0,050). **Festgelegt: Signal Text, Schwelle 0,806** (abgelehnt wird, was darunter liegt). Schon hier: Die Fragen außerhalb sind dem Gesetz genauso ähnlich wie beantwortbare (alle Fragen drehen sich um Miete)
    - **Prüfung** (Holdout, Nebenkosten, Nebenkosten 2, frische Fragen; `naehe_*_2026-10-01_1623…1626`): beantwortbar abgelehnt **0 von 85**, außerhalb erkannt **1 von 12** (nur ein Wert unter 0,806). Außerhalb Text 0,795–0,853, beantwortbar ab 0,806; Beispielfrage außerhalb 0,868–0,942, beantwortbar ab 0,879 → die Verteilungen liegen **vollständig übereinander**
    - **Entscheidung nach der Regel: verworfen** (1 − 0 = 1 < 2). Die Schwelle schadet nicht, bringt aber fast nichts
    - **Ursache:** Die Fragen außerhalb sind keine fachfremden Fragen („Wie backe ich Brot?“), sondern Mietfragen, die zufällig nicht im Gesetz stehen (Katze, Nachtruhe, Nachbar, Heizkostenverordnung). Für das Embedding-Modell sind sie genauso „mietrechtlich“ wie beantwortbare. Ob eine Frage beantwortet wird, entscheidet sich erst beim Lesen der Abschnitte → **Stufe 2 nötig: Prüfung durch das Sprachmodell** (eigener Prüfschritt oder schärfere Prompt-Regel), mit Groq zu messen
    - Code bleibt (`letzte_naehe`, `naehe`), keine Schwelle eingebaut
    - [x] **Stufe 2: strengerer Prompt** (vorbereitet 2026-10-01, gemessen 2026-10-02/03, **verworfen**). `--prompt streng` (`STRENGER_PROMPT` in `antwort.py`): Die weiche Regel „Wenn die Abschnitte die Frage nicht beantworten …“ ist ersetzt durch: erst prüfen, ob ein Abschnitt **genau den Fall** regelt (dieselben Beteiligten, derselbe Gegenstand; dasselbe Oberthema reicht nicht), sonst nur der feste Satz „In den gefundenen Gesetzesabschnitten habe ich dazu nichts gefunden.“ Alles andere am Prompt ist gleich (Test prüft das); `standard` ist Zeichen für Zeichen der bisherige Prompt
      - Formuliert anhand von Holdout 104 und 130 → der Holdout ist für diese Entscheidung **nicht** unabhängig. Geprüft wird deshalb an `mietrecht_frisch.json` (26 beantwortbar, 4 außerhalb; noch nie für Antworten benutzt), D, `--quellen bgb` (Standard), gleiches Sprachmodell und gleicher Prüfer
      - **Vorab festgelegte Regel:** je 3 Läufe standard und streng, abwechselnd. Übernommen, wenn streng im Mittel **mindestens 1 Frage außerhalb mehr** korrekt beantwortet (von 4) **und** bei den 26 beantwortbaren im Mittel **höchstens 1 Frage weniger** korrekt ist. Erst danach: eigener Prüfschritt (zusätzliche Anfrage) erwägen
      - Risiko, auf das bei der Auswertung zu achten ist: zu häufiges „nichts gefunden“ bei beantwortbaren Fragen, deren Abschnitt zwar gefunden, aber nur teilweise passend ist (z. B. 419 Wohnfläche, 427 Betreten / § 555a)
      - **Zwischenstand Tag 1** (2026-10-02, `antworten_mietrecht_frisch_2026-10-02_160652/161318/161939`), korrekt laut Prüfer:

        | Lauf | außerhalb (von 4) | beantwortbar (von 26) | nicht korrekt |
        |---|---|---|---|
        | standard 1 | 3 | 22 | 409, 412, 423, 426, **428** |
        | streng 1 | **4** | 20 | 409, 412, 415, 419, 423, 426 |
        | standard 2 | 3 | 22 | 406, 409, 412, 426, **428** |
        - 428 (Nachbar, laute Musik): standard gibt beide Male Ratschläge, streng antwortet mit dem festen Satz
        - Die zusätzlichen Fehler von streng (415, 419) sind **kein** übertriebenes „nichts gefunden“, sondern inhaltliche Fehler: 415 übersieht § 563 Abs. 2 (Partner ohne Ehe), 419 behauptet pauschal Minderung nach Fläche. Vermutlich Streuung; erst nach 3 Läufen je Variante entscheiden
        - 409, 412, 426 sind in allen drei Läufen falsch (Antwort lässt eine Einschränkung weg: Schonfrist, 8 %, Zwei-Jahres-Ausnahme)
      - **Ergebnis nach 3 Läufen je Variante** (Tag 2: `antworten_mietrecht_frisch_2026-10-03_232435/233518/234139`):

        | Lauf | außerhalb (von 4) | beantwortbar (von 26) | nicht korrekt |
        |---|---|---|---|
        | streng 2 | 4 | 22 | 406, 409, 412, 426 |
        | standard 3 | **4** | 20 (+ 418 ohne Urteil) | 409, 412, 415, 423, 426 |
        | streng 3 | 4 | 22 | 406, 409, 412, 426 |
        | **Mittel standard** | 3,33 | 21,33 (21,67, falls 418 korrekt) | |
        | **Mittel streng** | **4,00** | 21,33 | |
        - Regel Teil 1 (außerhalb ≥ +1): +0,67 → **nicht erfüllt**. Teil 2 (beantwortbar höchstens −1): 0 bzw. −0,33 → erfüllt. **Entscheidung: verworfen**, `standard` bleibt Standard
        - Standard 3: Frage 418 bekam wegen eines Netzwerkfehlers („Network is unreachable“) keine Antwort. Abweichung von der Ablaufregel („Lauf löschen und wiederholen“): Die Datei bleibt, weil 418 beantwortbar ist und Teil 1 nur von den 4 Fragen außerhalb abhängt. Die Entscheidung kann sich durch eine Wiederholung nicht ändern
        - Standard 3 hat 428 (Nachbar, Musik) diesmal auch abgelehnt → streng ist bei „außerhalb“ etwas verlässlicher (12/12 gegen 10/12), der Abstand ist aber kleiner als vorab gefordert
        - Die Tag-1-Vermutung bestätigt sich: 415 (Partner ohne Ehe, § 563 Abs. 2) ist auch bei standard falsch, also Streuung des Sprachmodells und kein Effekt des strengen Prompts. Übertriebenes „nichts gefunden“ bei einer beantwortbaren Frage gab es nur einmal: 406 in streng 3 (§ 573c lag vor). In standard 2 und streng 2 war 406 aus anderen Gründen falsch (Antwort zur Frist, aber nicht korrekt)
        - Gemeinsame Fehler beider Varianten: 409, 412, 426 in allen 6 Läufen (Einschränkung weggelassen) → das sind Fehler im Inhalt, kein Problem beim Ablehnen. Kandidat: Prüfer mit Einzelaussagen bzw. Zitatprüfung
        - `--prompt streng` bleibt als Option im Code (für spätere Vergleiche)
  - [ ] `BAAI/bge-m3` mit seiner gelernten Stichwortsuche („sparse“) als Ersatz für das verworfene BM25
  - [ ] Querverweisen folgen: zu den Top-5-Abschnitten die genannten Paragraphen („nach § 573 Abs. 2“) dazuholen
  - [ ] Zitate nach der Antwort prüfen (passt zu Schritt 4), Anlass 119 und 126
  - [ ] Heizkostenverordnung als weitere Quelle (Holdout 104)
- [ ] Sprachmodelle vergleichen (lokal vs. API) und das Ergebnis dokumentieren
- [ ] Jede Änderung mit Zahlen aus Etappe 3 belegen, **mit mehreren Läufen je Variante** (Streuung!)
- [x] Mess-Skript erweitern: `--wiederholungen N`, Ausgabe Mittelwert und Spannweite (in Schritt 2b gebaut)

## Etappe 5: Erweiterung und Veröffentlichung

- [ ] Falls weitere Gesetzesbereiche dazukommen: Paragraphen mit Text „(weggefallen)“ herausfiltern (im BGB 17 Stück, keiner in §§ 535–580a)
- [ ] Website-Loader (`loader/website.py`): Link → Haupttext extrahieren (z. B. mit `trafilatura`)
- [ ] Optional: PDF-Loader
- [x] Betriebskostenverordnung (BetrKV) aufnehmen: häufigstes Beratungsthema (37 %), steht aber nicht im BGB (siehe Statistik in Etappe 4) (2026-09-30)
  - `lade_betriebskosten()` (BetrKV § 1–2, mehr gibt es auf gesetze-im-internet.de nicht), `lade_alle_quellen()` = BGB + BetrKV für Kommandozeile und Weboberfläche
  - **Die Evaluation misst bewusst weiter nur das BGB** (`lade_mietrecht()`), damit die laufende Holdout-Serie und alle bisherigen Zahlen vergleichbar bleiben
  - Loader-Fix: Zwei `<LA>`-Satzteile stoßen im XML aneinander („Grundstücks,hierzu“) → Leerzeichen dazwischen
  - Zerleger teilt jetzt auch an Nummern „1.“, „2.“, wenn ein Paragraph keine Absätze hat: § 2 (1.079 Wörter, wäre ab ≈ 512 Tokens abgeschnitten worden) → 7 Abschnitte „BetrKV § 2 Nr. 1–3“ … „Nr. 17“, höchstens 368 Tokens. Insgesamt 137 statt 129 Abschnitte
  - **Geprüft: BGB-Abschnitte Zeichen für Zeichen unverändert** (Texte und Quellen, 129 Stück)
  - Beispielfragen für die 8 neuen Abschnitte erzeugt (gpt-oss-120b, Prompt um „oder Betriebskostenverordnung“ ergänzt). **Von Hand bereinigt:** Bei Nr. 17 („sonstige Betriebskosten“) nannten 5 von 8 Fragen Kosten, die ausdrücklich in anderen Nummern stehen (Treppenhaus, Garten, Flurlicht, Versicherung, Heizungsprüfung), 2 lasen den Stichtag 1.12.2021 falsch (gilt nur für Nr. 15). Nur die Sondermüll-Frage behalten, sonst würden diese Fragen auf Nr. 17 statt auf die richtige Nummer lenken
  - Stichprobe Suche (ohne Groq): „Muss ich den Hausmeister bezahlen?“ → BetrKV § 2 Nr. 11–14 auf Platz 1 (vorher nichts Passendes); Kaution unverändert
  - **Bekannte Schwäche:** Holdout-Frage 103 (Grundsteuer, lange Formulierung): „BetrKV § 2 Nr. 1–3“ über die Beispielfrage Platz 1 (0,971), über den Text nur Platz 28 (Text handelt größtenteils von Wasser) → RRF gesamt Platz 8. Kurz gefragt („Muss ich Grundsteuer zahlen?“) Platz 1. Nicht nachgestellt, weil 103 zum Holdout gehört
  - [x] **Eigene Testfragen zu Nebenkosten** (2026-09-30): `evaluation/nebenkosten.json`, 24 Fragen (20 Alltag, 4 außerhalb), geschrieben von einem **frischen Subagenten**, der nur den Gesetzestext (BGB §§ 556–556c, 560, BetrKV) sah, nicht Beispielfragen, Synonymliste, Plan oder Code. Erst Fragen formuliert (Entwurf mit 28, davon 4 vor dem Lesen gestrichen), dann zugeordnet, danach nichts geändert. Zuordnungen von Claude am Gesetzestext geprüft, alle übernommen
    - Neues Feld `nummern` (nur BetrKV § 2): `rang()` zählt einen nach Nummern geteilten Abschnitt nur, wenn er eine der erwarteten Nummern enthält (§ 2 ist in 7 Abschnitte geteilt, der Paragraph allein wäre zu großzügig). BGB-Fragen werden wie bisher nur am Paragraphen geprüft
    - Mess-Skript: `--quellen bgb|alle` (Standard `bgb` = bisheriges Verhalten, wird in den Einstellungen gespeichert). Gegenprobe Katalog mit D und `bgb`: unverändert 0,82 / 0,67
  - **Ergebnis Suche, Nebenkosten (20 Fragen)**, Treffer@5 / MRR:

    | Quellen | ohne Beispielfragen | mit Beispielfragen (D) |
    |---|---|---|
    | nur BGB | – | 0,45 / 0,46 |
    | BGB + BetrKV | 0,75 / 0,69 | **0,85 / 0,78** |
    - **Die BetrKV bringt +8 Fragen** (9 → 17 von 20), die Beispielfragen zusätzlich +2
    - Weiter verfehlt: **201 Grundsteuer** (in keiner Variante unter 10), 205 Verwaltungskosten (Platz 7, § 1 Abs. 2), 217 teure Reinigungsfirma (nicht unter 10; erwartet § 556 Wirtschaftlichkeit oder § 2 Nr. 9)
    - **Ursache 201, gleich wie Holdout 103:** „BetrKV § 2 Nr. 1–3“ über die Beispielfrage Platz 1, über den Text Platz 87 von 137 (der Abschnitt handelt fast nur von Wasser/Abwasser, Grundsteuer ist eine Zeile) → RRF Platz 20. Kandidat: § 2 **eine Nummer je Abschnitt** statt Gruppen bis 200 Wörter. Noch nicht umgesetzt: würde am selben Fragensatz eingestellt, an dem es gefunden wurde
  - **Nebenwirkung auf BGB-Fragen** (Katalog und Holdout mit D, `--quellen alle`): Katalog Treffer@5 unverändert 0,82 (MRR 0,67 → 0,66), Holdout **0,96 → 0,92** (−1 Frage). Beide Verschlechterungen haben dasselbe Muster: „Handwerker selbst holen, Kosten zurück“ (§ 536a; Katalog 4: Platz 2 → 5, Holdout 111: Platz 4 → 6). BetrKV § 1 (Instandhaltungskosten) und § 2 Nr. 11–14 (Hauswart) schieben sich davor. Verbessert: Holdout 101 (Abrechnungsfrist) Platz 2 → 1
  - Ergebnisdateien: `suche_nebenkosten_2026-09-30_153628` (BGB, D), `…153654` (alle, D), `…153729` (alle, ohne D), `suche_2026-09-30_153432` (Katalog, alle, D), `suche_holdout_2026-09-30_153452` (Holdout, alle, D)
  - [ ] Holdout-Fragen 103/104 neu bewerten: 103 (Grundsteuer) ist mit BetrKV nicht mehr „außerhalb der Daten“
  - [x] **BetrKV § 2 fein zerlegen** (eine Nummer je Abschnitt statt Gruppen bis 200 Wörter), mit dem Nutzer entschieden 2026-09-30: Prüfung an **neuen** Fragen, weil `nebenkosten.json` die Schwäche aufgedeckt hat und damit für diese Entscheidung nicht mehr unabhängig ist
    - Neue Fragen `evaluation/nebenkosten_2.json` von einem weiteren frischen Subagenten (gleiche Regeln, weiß nichts vom Umbau), vor dem Umbau geschrieben und festgelegt
    - **Vorab festgelegte Regel:** Fein wird übernommen, wenn es auf `nebenkosten_2` bei Treffer@5 nicht schlechter ist als grob **und** auf Katalog + Holdout (`--quellen alle`, D) zusammen höchstens 1 Frage verliert. `nebenkosten.json` wird nur ergänzend berichtet (dort eingestellt)
    - **Vorab festgelegte Bereinigung der Beispielfragen:** Gestrichen wird nur, was eine Kostenart nennt, die ausdrücklich unter einer anderen Nummer steht, oder den Stichtag 1.12.2021 außerhalb von Nr. 15 anwendet (wie beim ersten Mal)
    - Neue Fragen (Subagent): 15 Fragen, wortgleich mit dem Entwurf vor dem Lesen des Gesetzes. **Vor jeder Messung von Claude korrigiert:** 315 (Aufzug kaputt, Miete kürzen) ist Mietminderung § 536 und steht in unseren Daten → „alltag“ statt „außerhalb“ (der Subagent kannte nur die Nebenkosten-Paragraphen); 306 (Gastherme) Nummern 4, 5, 6 statt nur 4 (Subagent nannte 5 c/6 c selbst als möglich). Damit 14 messbare Fragen, 1 außerhalb. Commit `5e9f2c5` vor der ersten Messung
    - Umsetzung: `zerlegen.py` gruppiert Nummern nicht mehr, Einleitungssatz kommt zu Nr. 1, Text ohne Nummer am Ende zur letzten Nummer (der Stichtag-Satz zu Nr. 15 landet dadurch bei Nr. 17). 147 statt 137 Abschnitte, BGB wieder Zeichen für Zeichen unverändert
    - Beispielfragen für Nr. 1–3, 5–16 erzeugt (Nr. 4 und 17 gab es schon mit gleichem Text; alte Gruppen-Schlüssel bleiben in der Datei, damit „grob“ nachmessbar bleibt). Bereinigt nach der Regel: **Nr. 6 alle 8 gestrichen** (fragten nur nach Heizung → Nr. 4 oder nur nach Warmwasser → Nr. 5, keine nach der verbundenen Anlage), Nr. 5 eine (Heizung). Behalten: Waschküche bei Nr. 9/11, Fahrkorb bei Nr. 9, Hauswart putzt Treppen (steht in Nr. 14), Reparaturfragen (§ 1 Abs. 2, keine andere Nummer)
    - **Ergebnis** (`--quellen alle`, D), Treffer@5 / MRR:

      | Fragensatz | grob | fein |
      |---|---|---|
      | **nebenkosten_2 (14, unabhängig)** | 0,79 / 0,67 | 0,79 / 0,65 |
      | Katalog (34) | 0,82 / 0,66 | 0,82 / 0,67 |
      | Holdout (25) | 0,92 / 0,79 | **0,96** / 0,77 |
      | nebenkosten (20, eingestellt) | 0,85 / 0,78 | 0,90 / 0,79 |
    - **Entscheidung nach der Regel: fein übernommen** (nebenkosten_2 gleich, Katalog + Holdout +1). Die Handwerker-Fragen erholen sich (Katalog 4: Platz 5 → 2, Holdout 111: 6 → 5), der Holdout ist wieder bei 0,96 wie ohne BetrKV
    - **Ehrlich:** Auf den unabhängigen Fragen ist fein nicht besser (Treffer@1 0,57 → 0,50). Verbessert: 301 Aufzug (2 → 1), 305 Wasserzähler (4 → 2); verschlechtert: 306 Gastherme (1 → 3), 311 Verwaltung (1 → 2)
    - **Vermutung widerlegt:** Die Grundsteuer wird auch fein nicht gefunden (303 und 201 nicht unter 10). „BetrKV § 2 Nr. 1“ ist jetzt ein Satz mit dem Wort „Grundsteuer“, liegt über den Text aber auf Platz 100 („Grundsteuer auf Mieter umlegen – geht das?“) bzw. 79 (201); nur „Muss ich Grundsteuer zahlen?“ → Platz 1. Die Ursache war also nicht die Länge des Abschnitts: Das Embedding-Modell gewichtet ein seltenes, exaktes Fachwort schwächer als die übrigen Wörter („Mieter“, „umlegen“, „Nebenkostenabrechnung“ ziehen die BGB-Paragraphen zu Betriebskosten nach vorn) → **Kandidat: hybride Suche mit BM25** (Etappe 4, Varianten), die seltene gemeinsame Wörter belohnt
    - Ergebnisdateien: grob `suche_nebenkosten_2_2026-09-30_155445`; fein `suche_nebenkosten_2_2026-09-30_160037`, `suche_nebenkosten_2026-09-30_160103`, `suche_2026-09-30_160131`, `suche_holdout_2026-09-30_160158`
- [x] Weboberfläche mit **Streamlit** (2026-09-30): `src/rag_projekt/web.py`, Start mit `streamlit run src/rag_projekt/web.py` → http://localhost:8510 (fester Port, 8501 ist von einer anderen App belegt)
  - Chat-Ansicht, jede Frage einzeln beantwortet (wie Kommandozeile), gleiche Suche (D, BGB + BetrKV); unter jeder Antwort aufklappbar die gefundenen Abschnitte mit Volltext, zitierte markiert; Seitenleiste: was durchsucht wird, was fehlt, 4 Beispielfragen
  - Modelle werden mit `st.cache_resource` nur einmal geladen (Streamlit führt das Skript bei jeder Eingabe neu aus)
  - `.streamlit/config.toml`: nur `localhost`, keine Nutzungsstatistik an Streamlit
  - Zitat-Funktionen von `evaluation.py` nach `antwort.py` verschoben; neu `ist_zitiert()`: Paragraph muss stimmen, und nennt das Zitat Absatz/Nummer, muss er im Abschnitt stehen (Modelle zitieren uneinheitlich: nur 13 von 56 Zitaten exakt wie die Quelle). Evaluation unverändert
  - Getestet mit `streamlit.testing` (AppTest, ohne Browser): Start ohne Fehler, Klick auf Beispielfrage → Antwort mit [BetrKV § 2 Nr. 14]
- [x] README: Problem, Architektur, Messergebnisse, verworfene Ansätze, Grenzen, Installation, nächste Schritte (2026-09-30; auf Deutsch, Zahlen gegen PLAN.md und Ergebnisdateien geprüft)
- [ ] Code-Qualität: Tests, Type Hints, Formatierung
- [ ] Nur mit Zustimmung: GitHub-Repository (öffentlich/privat klären), Online-Demo (z. B. Hugging Face Spaces)
