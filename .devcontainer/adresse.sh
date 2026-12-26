#!/usr/bin/env bash
bash "$(dirname "$0")/start.sh"
if [ -n "$CODESPACE_NAME" ]; then
  url="https://${CODESPACE_NAME}-8080.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}/"
else
  url="http://localhost:8080/"
fi
printf '\n\n  Freeciv laeuft. Hier antippen:\n\n  %s\n\n' "$url"
