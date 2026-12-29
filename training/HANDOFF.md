# Übergabe (Stand 29.12.2026)

## Ziel
Gemma auf dieses Spiel trainieren. Danach möchte der Nutzer mit Gemma weiterarbeiten: Fragen stellen, Partien
starten, auswerten lassen. Besprochen ist: Selbst programmieren kann ein so kleines Modell nicht zuverlässig.
**Mit dem Training wurde noch nicht begonnen.**

## Einrichten auf dem neuen Rechner
1. Git, Docker, Python 3 und Ollama installieren, dann `git clone`, `git switch gemma-training`.
2. `docker compose up -d --build`, das Spiel läuft danach auf http://localhost:8080
3. `pip install websockets`, `ollama pull gemma3:4b`
4. Probe: `python training/run_games.py probe 20 301`
5. Grafikkarte prüfen: `nvidia-smi --query-gpu=name,memory.total --format=csv`

Der alte Rechner hat nur 2 GB Grafikspeicher (MX250), dort ist kein Training möglich.

## Was hier liegt
- `games/*.log.gz`: Protokolle von 81 Partien, 56 davon zu Ende gespielt, 5 mit Gemma. `games.json` ist die Liste
  mit Endständen. In jedem Protokoll stehen Lageberichte alle 10 Runden und alle Meldungen des Servers.
- `statistics/<Server>/*.json.gz`: Statistik je Partie (alle Völker, jede Runde, Ereignisse).
- `run_games.py` spielt mehrere Partien gleichzeitig, `pack_games.py` nimmt sie in die Sammlung auf.
- Nicht dabei: die Spielstände selbst (rund 350 MB). Für das Training werden sie nicht gebraucht.
- Spielregeln: `rulesets/webperimental/`, Hilfetexte in `web/man/`.

## Wie Gemma bisher eingebaut ist
`fragen()` in `tests/mitspieler.py`: Alle 20 Runden bekommt `gemma3:4b` über Ollama eine kurze Lage und wählt eine
von vier Strategien. Das ändert nur die Reihenfolge der Gebäude. Ob es hilft, wurde nie gemessen.
Mit `MODELL=` (leer) ist es aus, so liefen alle neueren Partien.

## Plan
1. **Assistent ohne Training:** Chat auf Deutsch mit festen Werkzeugen (Partie starten, Status, Auswertung,
   Regeln nachschlagen).
2. **Trainingsdaten:** Beispiele aus Lage, guter Entscheidung und Begründung, dazu Fragen und Antworten zu den
   Regeln. Ein Teil der Partien bleibt zum Prüfen übrig. Achtung: Aus schlechten Partien lernt Gemma schlechtes
   Spielen, deshalb nach Ergebnis auswählen.
3. **Training:** LoRA/QLoRA, Modellgröße nach Grafikspeicher (8 GB knapp für 4B, 12 GB gut, 24 GB auch 12B),
   dann als GGUF in Ollama laden.
4. **Messen:** dieselben Karten ohne Gemma, mit normalem und mit trainiertem Gemma.

## CivPlayerOne: Stand der neuen Spielweise (nur in diesem Zweig)
Wunsch des Nutzers: möglichst schnell viele Städte, dicht beieinander, mit Straßen verbunden, Handel treiben.
Eingebaut in `tests/mitspieler.py` (`BUILDER=0` schaltet es ab): dichte Bauplätze, mehr Siedler, Straßennetz,
Karawanen, Barbarenschutz, längeres Warten beim Technologietausch. Endpunkte nach 400 Runden, Stufe Normal:

| Karte (SEED) | alt | neu | neu + Barbarenschutz |
|---|---|---|---|
| 301 | 410 | 259 | 55 |
| 302 | 365 | 410 | 303 |
| 303 | 306 | - | 418 |

Die neuen Partien liefen mit `PARAMS={"city_target": 40}`, je Feld nur eine Partie. Gleiche Einstellungen
schwankten über 200 Runden um bis zu 26 Punkte. Noch nicht verlässlich besser, deshalb nicht in main. Gewonnen hat er noch nie.

Offene Probleme, das wichtigste zuerst:
1. Karte 301: Barbaren zerstörten die Hauptstadt, das löste einen Bürgerkrieg aus und sechs Städte gingen verloren.
   Idee: Hauptstadt früh mit Mauer und drei Wachen sichern, Barbaren mit schnellen Angreifern abfangen.
2. Das Land ist bei etwa 20 Städten voll. Die Sieger kommen auf 580 bis 1226 Punkte. Er braucht Schiffe und
   Städte auf anderen Inseln.
3. Am Ende einer Partie lagen 7808 Gold ungenutzt herum.

## CivConqueror
4 Siege in 5 Partien über 200 Runden (`KARTE=kontinent`, `WAR_FROM=90`, `GROUP=8`). Schwächen: Aufstände,
wenig Forschung, keine Schiffe. Über 400 Runden, auf „Schwer“ und auf Inselkarten nicht getestet.
