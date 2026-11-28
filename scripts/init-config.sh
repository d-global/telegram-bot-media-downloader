#!/usr/bin/env bash
# Create new root-only config files for Docker Compose. Does not read credentials.
set -euo pipefail
umask 077
[ "$(id -u)" -eq 0 ] || { echo "Run as root." >&2; exit 1; }
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/config"
if [ -e "$DEST" ] || [ -L "$DEST" ]; then echo "STOP: config already exists." >&2; exit 1; fi
mkdir -m 0700 -- "$DEST"
printf 'BOT_TOKEN=\nBOT_USERNAME=\n' > "$DEST/bot.env"
printf 'TELEGRAM_API_ID=\nTELEGRAM_API_HASH=\n' > "$DEST/telegram-api.env"
echo "CONFIG_READY: fill bot.env and telegram-api.env; enroll owner separately."
