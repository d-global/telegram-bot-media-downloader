#!/usr/bin/env bash
# Fresh dedicated Debian 13 host only. Installs but does not start anything.
set -euo pipefail
umask 022
[ "$(id -u)" -eq 0 ] || { echo "Run as root." >&2; exit 1; }
[ "$#" -eq 1 ] || { echo "Usage: sudo bash scripts/install-debian.sh /path/to/verified-build-directory" >&2; exit 2; }
. /etc/os-release
[ "$ID" = debian ] && [ "$VERSION_ID" = 13 ] || { echo "Debian 13 required." >&2; exit 1; }
[ "$(dpkg --print-architecture)" = amd64 ] || { echo "Only amd64 is covered by this candidate." >&2; exit 1; }
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$(realpath -- "$1")"
for p in /opt/media-downloader /etc/media-downloader /var/lib/media-downloader /var/lib/telegram-bot-api /etc/systemd/system/media-downloader.service /etc/systemd/system/telegram-bot-api.service; do
    if [ -e "$p" ] || [ -L "$p" ]; then echo "STOP: existing path $p" >&2; exit 1; fi
done
if getent passwd downloader >/dev/null || getent group downloader >/dev/null; then
    echo "STOP: downloader account or group already exists." >&2; exit 1
fi
test -f "$BUILD/telegram-bot-api" && test ! -L "$BUILD/telegram-bot-api"
test "$(cat "$BUILD/upstream-commit.txt")" = "$(cat "$ROOT/deploy/telegram-api-revision.txt")"
# Verify only the expected binary, not arbitrary paths from a checksum file.
EXPECTED="$(awk 'NF==2 && $2=="telegram-bot-api" {print $1}' "$BUILD/SHA256SUMS")"
[[ "$EXPECTED" =~ ^[0-9a-f]{64}$ ]]
ACTUAL="$(sha256sum "$BUILD/telegram-bot-api" | cut -d' ' -f1)"
test "$ACTUAL" = "$EXPECTED"
apt-get update
apt-get install -y --no-install-recommends ca-certificates python3 python3-venv ffmpeg quickjs util-linux libssl3t64 zlib1g libstdc++6 libatomic1
command -v qjs >/dev/null
# Keep the application and virtual environment root-owned.
install -d -m 0755 /opt/media-downloader /opt/media-downloader/bin
install -m 0755 "$BUILD/telegram-bot-api" /opt/media-downloader/bin/telegram-bot-api
install -m 0644 "$BUILD/LICENSE-telegram-bot-api.txt" /opt/media-downloader/LICENSE-telegram-bot-api.txt
install -m 0644 "$BUILD/LICENSE-tdlib.txt" /opt/media-downloader/LICENSE-tdlib.txt
ldd /opt/media-downloader/bin/telegram-bot-api > /opt/media-downloader/runtime-libraries.txt
! grep -q 'not found' /opt/media-downloader/runtime-libraries.txt
install -m 0644 "$ROOT/app/bot.py" /opt/media-downloader/bot.py
install -m 0644 "$ROOT/requirements.txt" /opt/media-downloader/requirements.txt
python3 -m venv /opt/media-downloader/venv
/opt/media-downloader/venv/bin/python -m pip install --no-cache-dir -r /opt/media-downloader/requirements.txt
/opt/media-downloader/venv/bin/python -m pip check
/opt/media-downloader/venv/bin/python -m py_compile /opt/media-downloader/bot.py
/opt/media-downloader/venv/bin/python "$ROOT/tests/test_bot.py" /opt/media-downloader/bot.py
useradd --system --user-group --home-dir /var/lib/media-downloader --shell /usr/sbin/nologin downloader
install -d -o downloader -g downloader -m 0700 /var/lib/media-downloader /var/lib/media-downloader/jobs /var/lib/telegram-bot-api
install -d -m 0700 /etc/media-downloader
(umask 077; printf 'BOT_TOKEN=\nBOT_USERNAME=\n' > /etc/media-downloader/bot.env)
(umask 077; printf 'TELEGRAM_API_ID=\nTELEGRAM_API_HASH=\n' > /etc/media-downloader/telegram-api.env)
runuser -u downloader -- /opt/media-downloader/venv/bin/python -c 'import requests, yt_dlp'
runuser -u downloader -- test -r /opt/media-downloader/bot.py
install -m 0644 "$ROOT/deploy/media-downloader.service" /etc/systemd/system/
install -m 0644 "$ROOT/deploy/telegram-bot-api.service" /etc/systemd/system/
systemctl daemon-reload
echo "INSTALL_COMPLETE: fill credentials and enroll owner before enabling services."
