# Freeciv mobil

Das echte Freeciv-web, verkleinert auf einen einzigen Dienst und angepasst fürs Handy.

## Nur mit dem Handy starten (GitHub Codespaces)

[Codespace öffnen](https://codespaces.new/davefit/freeciv-mobil?quickstart=1)

1. Link antippen, bei GitHub anmelden und den Codespace erstellen. Beim ersten Mal wird der Spielserver
   kompiliert, das dauert länger.
2. Wenn der Editor offen ist, steht unten im Terminal die Spieladresse. Antippen und spielen.
3. Die Adresse ist privat: Nur du kommst mit deinem GitHub-Konto hinein.

Ohne Aktivität hält GitHub den Codespace an. Dann unter https://github.com/codespaces wieder starten.
Spielstände liegen im Codespace und verschwinden, wenn du ihn löschst.

## Auf einem eigenen Rechner starten

Du brauchst Docker auf einem PC, Mac, NAS oder Server.

1. Paket entpacken und im Terminal in den Ordner wechseln.
2. `docker compose up -d --build` ausführen. Der erste Start kompiliert den Spielserver und dauert deshalb länger.
3. Am selben Gerät `http://localhost:8080` öffnen.
4. Am Handy im gleichen WLAN `http://<IP-des-Rechners>:8080` öffnen.

Beenden: `docker compose down`. Spielstände bleiben erhalten.
Falls etwas klemmt: `docker compose logs`.

## Als App auf dem iPhone

1. Die Adresse in Safari öffnen.
2. Teilen-Symbol antippen, dann „Zum Home-Bildschirm“.
3. Freeciv über das neue Icon starten. Es öffnet sich ohne Safari-Leisten.

Der Spielserver muss dabei laufen und erreichbar sein, offline geht es nicht. Über `http://` im
Heimnetz funktioniert das Icon ebenfalls, nur die Hinweisseite „Server nicht erreichbar“ braucht HTTPS.
Verwende gleich die endgültige Adresse: Ändert sie sich, musst du das Icon neu anlegen.

## Verändern

| Was | Wo | Wirkt ab |
|---|---|---|
| Einheiten, Gebäude, Technologien, Gelände | `rulesets/webperimental/*.ruleset` | nächster neuer Partie |
| Kartengröße, Zahl der Gegner, Autosave | `config/game.serv` | nächster neuer Partie |
| Bedienung und Aussehen | `mods/*.js`, `mods/*.css` | Neuladen der Seite |
| Original-Client | `web/javascript`, `web/css` | Neuladen der Seite |

Beispiel: In `rulesets/webperimental/units.ruleset` beim Eintrag `Settlers` den Wert
`move_rate` von 1 auf 3 setzen, dann eine neue Partie starten.

Andere Regelwerke: in `config/game.serv` die Zeile `rulesetdir` ändern, zum Beispiel auf `civ2civ3`.

## Im Internet betreiben

Ohne Passwort kann jeder mitspielen, der die Adresse kennt. Deshalb vorher:

1. Datei `.env` anlegen mit `FREECIV_PASSWORD=` und einem langen Passwort.
2. Einen Reverse-Proxy mit HTTPS davorsetzen (zum Beispiel Caddy), der auch WebSockets weiterleitet.

## Unterschiede zum Original

- nginx, Tomcat, MariaDB, publite2 und freeciv-proxy sind durch `server.py` ersetzt.
- Keine Benutzerkonten, kein Mehrspieler-Verzeichnis, kein Spiel per E-Mail, keine Musik.
- Nach einer Unterbrechung verbindet sich das Handy neu. Die Partie wartet eine Stunde auf dich
  (`IDLE_SECONDS`), danach bleibt der Autosave.
- Jede Partie hat eigene Spielstände (`partie-<Startzeit>-…`), aufgehoben werden die neuesten 15 je Partie
  (`KEEP_AUTOSAVES`). Auch ein geladener Spielstand läuft als neue Partie weiter und überschreibt nichts.
- Statistik im Menü des Spiels: Punkte nach Posten, Verlaufskurven, Forschung, Wunder und eine Chronik aller Völker.
  Beendete Partien stehen in der Ruhmeshalle auf der Startseite. Die Daten schreibt `config/chronik.lua`,
  abgelegt werden sie unter `saves/_statistik`.
- Neue Partien beginnen ohne Anführer (`startunits` in `config/game.serv`). Scheidet dein Volk aus, spielen die anderen Völker die Partie bis Runde 400 zu Ende (`END_TURN`, mindestens
- Zur Auswahl stehen 40 Völker: die aus dem ersten Civilization und weitere alte Völker (Gruppe `Klassisch` in `rulesets/nation/`).
- Zwei eigene Computerspieler zum Testen: `tests/mitspieler.py` (CivPlayerOne, baut auf) und `tests/conqueror.py` (CivConqueror, erobert). `tests/training.py` lässt CivPlayerOne aus verlorenen Partien lernen, das Gelernte steht in `tests/civplayerone.json`.
  aber 50 weitere Runden).
- Neue deutsche Oberfläche fürs Handy (`mods/20-oberflaeche.js` und `.css`). Die alte gibt es im Menü unter „Klassische Ansicht“.
- Der Client lädt beim Spielen nichts von Google oder anderen fremden Servern.

## Lizenz

Client und `server.py`: GNU AGPL v3 (`LICENSE.txt`). Der Freeciv-C-Server: GNU GPL v2 oder neuer.
Quellstand: https://github.com/freeciv/freeciv-web, Commit c19ce060fadc99663f8aba3652ca94b07174467c.
Machst du deine geänderte Fassung für andere über das Netz zugänglich, musst du ihnen auch deren
Quellcode anbieten.
