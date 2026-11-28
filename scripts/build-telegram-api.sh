#!/usr/bin/env bash
# Build the pinned upstream server as an unprivileged user. No credentials.
set -euo pipefail
umask 022
if [ "$(id -u)" -eq 0 ]; then
    echo "Build as a non-root user." >&2; exit 1
fi
if [ "$#" -ne 1 ]; then
    echo "Usage: bash scripts/build-telegram-api.sh /path/to/new/output-directory" >&2; exit 2
fi
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
REV="$(cat "$ROOT/deploy/telegram-api-revision.txt")"
[[ "$REV" =~ ^[0-9a-f]{40}$ ]]
OUT="$(realpath -m -- "$1")"
test ! -e "$OUT"
mkdir -p -- "$OUT"
WORK="$(mktemp -d)"
trap 'rm -rf -- "$WORK"' EXIT
git init "$WORK/src"
git -C "$WORK/src" remote add origin https://github.com/tdlib/telegram-bot-api.git
git -C "$WORK/src" fetch --depth 1 origin "$REV"
git -C "$WORK/src" checkout --detach FETCH_HEAD
test "$(git -C "$WORK/src" rev-parse HEAD)" = "$REV"
git -C "$WORK/src" submodule update --init --recursive --depth 1
cmake -S "$WORK/src" -B "$WORK/build" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$WORK/build" --target telegram-bot-api --parallel 1
install -m 0755 "$WORK/build/telegram-bot-api" "$OUT/telegram-bot-api"
printf '%s\n' "$REV" > "$OUT/upstream-commit.txt"
git -C "$WORK/src" submodule status --recursive > "$OUT/upstream-submodules.txt"
install -m 0644 "$WORK/src/LICENSE_1_0.txt" "$OUT/LICENSE-telegram-bot-api.txt"
install -m 0644 "$WORK/src/td/LICENSE_1_0.txt" "$OUT/LICENSE-tdlib.txt"
ldd "$OUT/telegram-bot-api" > "$OUT/runtime-libraries.txt"
! grep -q 'not found' "$OUT/runtime-libraries.txt"
"$OUT/telegram-bot-api" --help > "$OUT/help.txt" 2>&1 || true
grep -q -- '--local' "$OUT/help.txt"
(cd "$OUT" && sha256sum telegram-bot-api > SHA256SUMS)
echo "BUILD_COMPLETE"
