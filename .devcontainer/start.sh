#!/usr/bin/env bash
# Startet den Spielserver im Hintergrund, falls er noch nicht laeuft.
cd "$(dirname "$0")/.." || exit 1
# Neueste Fassung holen; ohne Netz oder bei eigenen Aenderungen einfach weiter
timeout 20 git pull --ff-only -q 2>/dev/null || true
mkdir -p logs saves
curl -fs -o /dev/null http://localhost:8080/ && exit 0
setsid nohup python3 server.py > logs/server.log 2>&1 < /dev/null &
for _ in $(seq 20); do curl -fs -o /dev/null http://localhost:8080/ && exit 0; sleep 0.5; done
cat logs/server.log; exit 1
