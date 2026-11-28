#!/usr/bin/env python3
"""One-time owner enrollment; run as root on the dedicated server, before bot polling."""
import argparse
import stat
import fcntl
import json
import os
import re
import secrets
import time
import urllib.request
from pathlib import Path


def main():
    if os.geteuid() != 0:
        raise SystemExit("STOP: root required")
    parser = argparse.ArgumentParser(description="Enroll a new bot owner or explicitly migrate a new bot from cloud to local API.")
    parser.add_argument("--config-dir", type=Path, default=Path("/etc/media-downloader"))
    parser.add_argument("--logout-cloud", action="store_true", help="Explicit one-time cloud logout after owner enrollment.")
    args = parser.parse_args()
    base = args.config_dir
    owner = base / "owner.env"
    if base.is_symlink() or base.stat().st_uid != 0 or stat.S_IMODE(base.stat().st_mode) & 0o077:
        raise SystemExit("STOP: configuration directory must be root-only")
    os.umask(0o077)
    for path in (base / "bot.env",):
        if path.is_symlink() or path.stat().st_uid != 0 or stat.S_IMODE(path.stat().st_mode) & 0o077:
            raise SystemExit("STOP: credentials must be root-only")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with (base / ".enroll.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.logout_cloud:
            if owner.is_symlink() or not owner.is_file() or owner.stat().st_uid != 0 or stat.S_IMODE(owner.stat().st_mode) & 0o077:
                raise SystemExit("STOP: enroll owner first, using a root-only owner file")
            if not re.fullmatch(r"OWNER_ID=[1-9][0-9]*", owner.read_text().strip()):
                raise SystemExit("STOP: invalid owner file")
        elif owner.exists() or owner.is_symlink():
            raise SystemExit("STOP: owner already configured")
        config = dict(line.split("=", 1) for line in (base / "bot.env").read_text().splitlines()
                      if "=" in line and not line.lstrip().startswith("#"))
        token = config["BOT_TOKEN"].strip()
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise SystemExit("STOP: invalid BOT_TOKEN")
        username = config["BOT_USERNAME"].strip().removeprefix("@")
        if not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username) or not username.lower().endswith("bot"):
            raise SystemExit("STOP: invalid BOT_USERNAME")
        def api(method, **params):
            req = urllib.request.Request(
                "https://api.telegram.org/bot" + token + "/" + method,
                data=json.dumps(params).encode(),
                headers={"Content-Type": "application/json"},
            )
            with opener.open(req, timeout=25) as response:
                result = json.load(response)
            if not result.get("ok"):
                raise RuntimeError("API failure")
            return result["result"]
        if api("getMe")["username"].lower() != username.lower():
            raise SystemExit("STOP: wrong bot")
        if api("getWebhookInfo").get("url"):
            raise SystemExit("STOP: webhook configured")
        if args.logout_cloud:
            if api("logOut") is not True:
                raise SystemExit("STOP: cloud logout not confirmed")
            print("CLOUD_LOGOUT=OK; start the local API, do not repeat this command.", flush=True)
            return
        code = secrets.token_urlsafe(24)
        print(f"Send this command to @{username} privately:", flush=True)
        print("/start " + code, flush=True)
        deadline = time.monotonic() + 180
        offset = 0
        while time.monotonic() < deadline:
            for update in api("getUpdates", offset=offset, timeout=10,
                              allowed_updates=["message"]):
                offset = update["update_id"] + 1
                msg = update.get("message", {})
                user = msg.get("from", {})
                chat = msg.get("chat", {})
                uid = user.get("id")
                if (chat.get("type") != "private" or user.get("is_bot")
                    or not isinstance(uid, int) or uid <= 0 or chat.get("id") != uid
                    or msg.get("text") != "/start " + code):
                    continue
                fd = os.open(owner, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(f"OWNER_ID={uid}\n")
                print("OWNER_SAVED=OK", flush=True)
                try:
                    language = user.get("language_code", "")
                    ru = isinstance(language, str) and language.lower().replace("_", "-").split("-")[0] == "ru"
                    api("sendMessage", chat_id=uid, text="Владелец зарегистрирован." if ru else "Owner registered.")
                    print("TELEGRAM_REPLY=OK", flush=True)
                except Exception:
                    print("TELEGRAM_REPLY=FAILED; owner saved", flush=True)
                return
        raise SystemExit("TIMEOUT: rerun to get a new code")

if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("STOP: enrollment failed; no credentials printed")
