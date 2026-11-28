#!/usr/bin/env python3
"""Self-hosted media downloader: local Telegram Bot API, supported public media links."""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
import requests
from html import escape
import fcntl
import ipaddress
import socket

# Only the local systemd endpoint or the private Compose service is accepted.
API_BASE = os.environ.get("BOT_API_BASE", "http://127.0.0.1:8081")
if API_BASE not in ("http://127.0.0.1:8081", "http://telegram-bot-api:8081"):
    raise ValueError("Invalid local BOT_API_BASE")

TOKEN = os.environ["BOT_TOKEN"]
OWNER = int(os.environ["OWNER_ID"])
if OWNER <= 0:
    raise ValueError("Invalid OWNER_ID")
BOT = os.environ["BOT_USERNAME"].strip().removeprefix("@")
if not re.fullmatch(r"[A-Za-z0-9_]{5,32}", BOT) or not BOT.lower().endswith("bot"):
    raise ValueError("Invalid BOT_USERNAME")
DB = sqlite3.connect("/var/lib/media-downloader/access.sqlite3")
DB.executescript("""
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS invites (hash TEXT PRIMARY KEY, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS site_icons (platform TEXT PRIMARY KEY, emoji_id TEXT NOT NULL, alt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS languages (uid INTEGER PRIMARY KEY, locale TEXT NOT NULL CHECK(locale IN ('ru','en')));
""")
DB.commit()

# Locale-independent message keys. No network translation, no global current locale.
MESSAGES = {
    "nonpublic_address": {"ru":"Не удалось подтвердить публичный адрес площадки. Проверь ссылку и DNS.", "en":"Could not confirm a public platform address. Check the URL and DNS."},
    "invite_limit": {"ru":"Слишком много неиспользованных приглашений. Отмени старые через /revoke invites.", "en":"Too many unused invitations. Revoke them with /revoke invites."},
    "icons_help": {
        "ru": "Для логотипов отправь одним сообщением /siteicons, затем с новой строки каждый фирменный Custom Emoji и название площадки. Например: значок YouTube + YouTube. Нужны именно пользовательские эмодзи из набора, не стикеры.",
        "en": "Send /siteicons in one message, followed by a custom emoji and its platform name on each new line. For example: YouTube icon + YouTube. Use custom emoji from a pack, not stickers."
    },
    "icons_saved": {
        "ru": "Логотипов обновлено: {updated}. Всего настроено: {count}/{total}.",
        "en": "Icons updated: {updated}. Configured: {count}/{total}."
    },
    "sites_title": {
        "ru": "🌐 Поддерживаемые платформы",
        "en": "🌐 Supported platforms"
    },
    "sites_video": {
        "ru": "Видео и короткие ролики",
        "en": "Video and short clips"
    },
    "sites_audio": {
        "ru": "Музыка и аудио",
        "en": "Music and audio"
    },
    "sites_prompt": {
        "ru": "Пришли ссылку на отдельное публичное видео или трек.",
        "en": "Send a link to a single public video or track."
    },
    "sites_caveat": {
        "ru": "Доступность зависит от площадки. Скачивай только разрешённые материалы.",
        "en": "Availability depends on the platform. Download only content you are permitted to download."
    },
    "size_unknown": {
        "ru": "вес ?",
        "en": "size ?"
    },
    "size_gib": {
        "ru": "≈{amount:.2f} ГиБ",
        "en": "≈{amount:.2f} GiB"
    },
    "size_mib": {
        "ru": "≈{amount:.1f} МиБ",
        "en": "≈{amount:.1f} MiB"
    },
    "progress_stream": {
        "ru": "Текущий поток: {amount:.1f} МиБ",
        "en": "Current stream: {amount:.1f} MiB"
    },
    "progress_total": {
        "ru": " из {amount:.1f} МиБ · {pct:.0f}%",
        "en": " of {amount:.1f} MiB · {pct:.0f}%"
    },
    "progress_speed": {
        "ru": "\nСкорость: {amount:.2f} МиБ/с",
        "en": "\nSpeed: {amount:.2f} MiB/s"
    },
    "progress_eta": {
        "ru": " · Осталось: {minutes}:{seconds:02d}",
        "en": " · Remaining: {minutes}:{seconds:02d}"
    },
    "job_error": {
        "ru": "Не удалось обработать файл.",
        "en": "Could not process the file."
    },
    "no_formats": {
        "ru": "Нет подходящих форматов MP4/MP3 в пределах лимита 1,9 ГБ.",
        "en": "No suitable MP4/MP3 formats within the 1.9 GB limit."
    },
    "restricted": {
        "ru": "Плейлисты, трансляции, файлы с неизвестной длительностью и видео длиннее 30 минут не поддерживаются.",
        "en": "Playlists, live streams, media of unknown duration and videos longer than 30 minutes are not supported."
    },
    "uncertain": {
        "ru": "Отправка не подтверждена. Временная копия сохранена на 24 часа.",
        "en": "Delivery is unconfirmed. The temporary copy is retained for 24 hours."
    },
    "probe_error": {
        "ru": "Не удалось получить форматы. Возможно, нужна авторизация, сайт ограничил доступ или ссылка не поддерживается. Для короткой ссылки попробуй полную.",
        "en": "Could not retrieve formats. The site may require authentication, restrict access or not support this link. Try the full URL instead of a short link."
    },
    "low_disk": {
        "ru": "Недостаточно свободного места или превышен лимит временных файлов.",
        "en": "Not enough free space or temporary-file limit exceeded."
    },
    "cleaned": {
        "ru": "\nВременная копия удалена.",
        "en": "\nTemporary copy removed."
    },
    "cleanup_deferred": {
        "ru": "\nОчистка отложена.",
        "en": "\nCleanup deferred."
    },
    "mp3_unavailable": {
        "ru": "MP3 недоступен или очередь заполнена.",
        "en": "MP3 is unavailable or the queue is full."
    },
    "sent": {
        "ru": "Файл отправлен: {amount:.1f} МиБ.",
        "en": "File sent: {amount:.1f} MiB."
    },
    "cancel_button": {
        "ru": "✖ Отмена",
        "en": "✖ Cancel"
    },
    "phase_queued_probe": {
        "ru": "⏳ В очереди на проверку",
        "en": "⏳ Queued for format check"
    },
    "phase_probing": {
        "ru": "🔎 Проверяю форматы",
        "en": "🔎 Checking formats"
    },
    "phase_menu": {
        "ru": "🎬 Выбери качество",
        "en": "🎬 Select quality"
    },
    "phase_queued_download": {
        "ru": "⏳ В очереди на скачивание",
        "en": "⏳ Queued for download"
    },
    "phase_downloading": {
        "ru": "⬇️ Скачиваю",
        "en": "⬇️ Downloading"
    },
    "phase_processing": {
        "ru": "⚙️ Обрабатываю файл",
        "en": "⚙️ Processing file"
    },
    "phase_uploading": {
        "ru": "📤 Отправляю в Telegram",
        "en": "📤 Sending to Telegram"
    },
    "phase_done": {
        "ru": "✅ Готово",
        "en": "✅ Done"
    },
    "phase_cancelled": {
        "ru": "✖ Отменено",
        "en": "✖ Cancelled"
    },
    "phase_expired": {
        "ru": "⌛ Меню устарело",
        "en": "⌛ Menu expired"
    },
    "phase_error": {
        "ru": "Не удалось выполнить",
        "en": "Unable to complete"
    },
    "phase_uncertain": {
        "ru": "⚠️ Отправка не подтверждена",
        "en": "⚠️ Delivery unconfirmed"
    },
    "estimate_help": {
        "ru": "Вес примерный, включая звук. МиБ = 1 048 576 байт.",
        "en": "Estimated size includes audio. MiB = 1,048,576 bytes."
    },
    "menu_ttl": {
        "ru": "Меню действует 10 минут.",
        "en": "Menu expires in 10 minutes."
    },
    "group_low": {
        "ru": "📱 Экономия трафика",
        "en": "📱 Data saver"
    },
    "group_high": {
        "ru": "📺 Высокое качество",
        "en": "📺 High quality"
    },
    "group_audio": {
        "ru": "🎧 Аудио",
        "en": "🎧 Audio"
    },
    "source_video": {
        "ru": "Видео · исходное",
        "en": "Video · source"
    },
    "stopped": {
        "ru": "Задание остановлено.",
        "en": "Task stopped."
    },
    "send_again": {
        "ru": "Пришли ссылку ещё раз.",
        "en": "Send the link again."
    },
    "selected_format": {
        "ru": "MP4 · выбранный формат",
        "en": "MP4 · selected format"
    },
    "cancel_pending": {
        "ru": "Отмена запрошена…",
        "en": "Cancellation requested…"
    },
    "upload_warning": {
        "ru": "Отправку уже нельзя надёжно остановить. Процент Telegram не сообщает.",
        "en": "Sending can no longer be reliably stopped. Telegram does not report upload progress."
    },
    "height_limit": {
        "ru": "MP4 · до {height}p",
        "en": "MP4 · up to {height}p"
    },
    "elapsed": {
        "ru": "Этап выполняется: {minutes}:{seconds:02d}",
        "en": "Stage elapsed: {minutes}:{seconds:02d}"
    },
    "busy": {
        "ru": "У тебя уже есть задание. Заверши его или нажми «Отмена».",
        "en": "You already have a task. Finish it or tap Cancel."
    },
    "queue_full": {
        "ru": "Очередь заполнена. Попробуй позже.",
        "en": "Queue is full. Try again later."
    },
    "no_access": {
        "ru": "Нет доступа.",
        "en": "Access denied."
    },
    "menu_expired": {
        "ru": "Меню устарело.",
        "en": "Menu expired."
    },
    "cancel_requested": {
        "ru": "Отмена запрошена.",
        "en": "Cancellation requested."
    },
    "too_late": {
        "ru": "Этот этап уже нельзя отменить.",
        "en": "This stage can no longer be cancelled."
    },
    "queue_retry": {
        "ru": "Очередь заполнена, попробуй позже.",
        "en": "Queue is full; try again later."
    },
    "queued": {
        "ru": "Добавлено в очередь.",
        "en": "Added to the queue."
    },
    "invite_only": {
        "ru": "Доступ только по приглашению владельца.",
        "en": "Access is by invitation from the owner only."
    },
    "welcome": {
        "ru": "Доступ разрешён. Пришли ссылку на видео или музыку и выбери доступное качество или MP3. Поддерживаемые сайты: /sites. Только материалы, которые разрешено скачивать. Лимит 1,9 ГБ, 30 минут. /language — язык.",
        "en": "Access granted. Send a video or music link and select available quality or MP3. Supported sites: /sites. Download only permitted content. Limit: 1.9 GB, 30 minutes. /language — language."
    },
    "owner_menu": {
        "ru": "\n\n/invite — приглашение\n/users — пользователи\n/revoke ID — удалить доступ\n/revoke invites — отменить неиспользованные приглашения\n/status — состояние\n/siteicons — иконки платформ",
        "en": "\n\n/invite — invitation\n/users — users\n/revoke ID — revoke access\n/revoke invites — cancel unused invitations\n/status — status\n/siteicons — platform icons"
    },
    "invite_prefix": {
        "ru": "Одноразовое приглашение на 7 дней:\nhttps://t.me/",
        "en": "Single-use invitation, valid for 7 days:\nhttps://t.me/"
    },
    "users_usage": {
        "ru": "Используй /users или /users ID.",
        "en": "Use /users or /users ID."
    },
    "no_users": {
        "ru": "Нет пользователей на этой странице.",
        "en": "No users on this page."
    },
    "next_page": {
        "ru": "\nСледующая страница: /users ",
        "en": "\nNext page: /users "
    },
    "users_list": {
        "ru": "Владелец: {owner}\nПользователей: {count}\n{listing}",
        "en": "Owner: {owner}\nUsers: {count}\n{listing}"
    },
    "revoked_invites": {
        "ru": "Все неиспользованные приглашения отменены.",
        "en": "All unused invitations have been revoked."
    },
    "revoked": {
        "ru": "Доступ отозван.",
        "en": "Access revoked."
    },
    "user_missing": {
        "ru": "Пользователь не найден.",
        "en": "User not found."
    },
    "revoke_usage": {
        "ru": "Используй /revoke ID или /revoke invites.",
        "en": "Use /revoke ID or /revoke invites."
    },
    "status": {
        "ru": "Бот работает. Доступ по приглашениям. Заданий в очереди: {queued}. Локальный API. Лимит файла 1,9 ГБ.",
        "en": "Bot is running. Invitation-only access. Queued tasks: {queued}. Local API. File limit: 1.9 GB."
    },
    "url_help": {
        "ru": "Пришли HTTPS-ссылку на отдельное видео или трек. Список площадок: /sites.",
        "en": "Send an HTTPS link to a single video or track. Supported sites: /sites."
    },
    "language_saved": {
        "ru": "Язык сохранён. Новые задания будут использовать выбранный язык.",
        "en": "Language saved. New tasks will use the selected language."
    },
    "choose_language": {
        "ru": "Выбери язык / Select language",
        "en": "Select language / Выбери язык"
    },
    "auto_language": {
        "ru": "Автоматически (Telegram)",
        "en": "Automatic (Telegram)"
    }
}

def tr(locale, key, **values):
    pair = MESSAGES[key]
    return pair.get(locale, pair["en"]).format(**values)

def detect_locale(code):
    return "ru" if isinstance(code, str) and code.lower().replace("_", "-").split("-")[0] == "ru" else "en"

def user_locale(uid, code=None):
    row = DB.execute("SELECT locale FROM languages WHERE uid=?", (uid,)).fetchone()
    return row[0] if row and row[0] in ("ru", "en") else detect_locale(code)

def choose_language(uid, choice, code=None):
    if not allowed(uid):
        raise PermissionError("language access denied")
    with DB:
        if choice == "auto":
            DB.execute("DELETE FROM languages WHERE uid=?", (uid,))
        elif choice in ("ru", "en"):
            DB.execute("INSERT OR REPLACE INTO languages VALUES (?,?)", (uid, choice))
        else:
            raise ValueError("invalid locale")
    return user_locale(uid, code)

PLATFORM_RU = {"VK":"ВКонтакте", "Odnoklassniki":"Одноклассники", "Dzen":"Дзен"}

def platform_display(name, locale):
    return PLATFORM_RU.get(name, name) if locale == "ru" else name

class ApiError(RuntimeError):
    pass

def api(method, request_timeout=35, **data):
    try:
        with requests.Session() as session:
            session.trust_env = False
            with session.post(API_BASE + "/bot" + TOKEN + "/" + method,
                              json=data, timeout=(5, request_timeout),
                              allow_redirects=False) as response:
                result = response.json()
                if not isinstance(result, dict):
                    raise ApiError(method + ":invalid_response")
                if not response.ok or not result.get("ok"):
                    code = result.get("error_code", response.status_code)
                    raise ApiError(method + ":" + str(code if isinstance(code, int) else 0))
                return result["result"]
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(method + ":" + type(exc).__name__) from None

def send(uid, text):
    api("sendMessage", chat_id=uid, text=text)

def digest(code):
    return hashlib.sha256(code.encode()).hexdigest()

def allowed(uid):
    return uid == OWNER or DB.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone() is not None


# Local API limits. Accept only explicitly supported public media URLs.
import queue
import threading
import tempfile
import subprocess
import signal
import shutil
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, urlunsplit
STATE_DIR = Path("/var/lib/media-downloader")
SPOOL = STATE_DIR / "jobs"
MAX_BYTES = 1_900_000_000
MIN_FREE = 8 * 1024**3
ACTIVE_RESERVE = 1024**3
MAX_JOB_BYTES = 3 * MAX_BYTES + 32 * 1024**2
MAX_RETAINED_BYTES = 2 * MAX_BYTES
MAX_WORK_ENTRIES = 4096
MAX_PENDING_INVITES = 100
JOBS = queue.Queue(maxsize=10)
LOCK = threading.RLock()
QUALITIES = (144, 240, 360, 480, 720, 1080)
TASKS = {}
MENU_TTL = 600
MENU_LIMIT = 256
RETAIN_SECONDS = 86400
EDIT_INTERVAL = 4
TERMINAL = {"done", "cancelled", "error", "uncertain", "expired"}
CANCELLABLE = {"queued_probe", "probing", "menu", "queued_download", "downloading", "processing"}

class Cancelled(RuntimeError):
    pass

class Task:
    def __init__(self, uid, url, audio=None, locale="en"):
        self.locale = locale if locale in ("ru", "en") else "en"
        self.uid, self.url, self.audio = uid, url, audio
        self.platform = platform_name(url)
        self.selectors = {}
        self.selected_format = None
        self.auto_audio = False
        self.code = secrets.token_urlsafe(12)
        self.height = 1080
        self.phase = "queued_probe" if audio is None else "queued_download"
        self.since = time.monotonic()
        self.created = self.since
        self.cancel = threading.Event()
        self.message_id = None
        self.rich = True
        self.styled = True
        self.options = {}
        self.progress = ""
        self.detail = ""
        self.last = None
        self.last_edit = 0.0

def phase(task, value, detail=""):
    with LOCK:
        task.phase, task.since = value, time.monotonic()
        task.detail, task.progress = detail, ""

def check_cancel(task):
    if task.cancel.is_set():
        raise Cancelled("cancelled")

def stop_task(task):
    with LOCK:
        if task.phase not in CANCELLABLE:
            return False
        task.cancel.set()
        if task.phase in {"queued_probe", "queued_download", "menu"}:
            phase(task, "cancelled")
        return True

def youtube_url(text):
    try:
        u = urlsplit(text.strip())
        if u.scheme != "https" or u.username or u.password or u.port is not None:
            return None
        if u.hostname in ("www.youtube.com", "youtube.com", "m.youtube.com"):
            if u.path == "/watch":
                ids = parse_qs(u.query).get("v", [])
                video = ids[0] if len(ids) == 1 else ""
            elif u.path.startswith("/shorts/"):
                video = u.path.removeprefix("/shorts/")
            else:
                return None
        elif u.hostname == "youtu.be":
            video = u.path.removeprefix("/")
        else:
            return None
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            return None
        return "https://www.youtube.com/watch?v=" + video
    except ValueError:
        return None

# Exact public host names, not arbitrary URLs or domain suffix matches.
PLATFORMS = {
    "YouTube": ("youtube.com","www.youtube.com","m.youtube.com","youtu.be"),
    "TikTok": ("tiktok.com","www.tiktok.com","m.tiktok.com","vm.tiktok.com","vt.tiktok.com"),
    "Instagram": ("instagram.com","www.instagram.com","m.instagram.com"),
    "VK": ("vk.com","www.vk.com","m.vk.com","vkvideo.ru","www.vkvideo.ru","m.vkvideo.ru"),
    "RuTube": ("rutube.ru","www.rutube.ru"),
    "Odnoklassniki": ("ok.ru","www.ok.ru","m.ok.ru","odnoklassniki.ru","www.odnoklassniki.ru"),
    "Dzen": ("dzen.ru","www.dzen.ru"),
    "Facebook": ("facebook.com","www.facebook.com","m.facebook.com","web.facebook.com","fb.watch"),
    "X (Twitter)": ("x.com","www.x.com","twitter.com","www.twitter.com","mobile.twitter.com"),
    "Pinterest": ("pinterest.com","www.pinterest.com","pinterest.ru","www.pinterest.ru","pin.it"),
    "Twitch": ("twitch.tv","www.twitch.tv","m.twitch.tv","clips.twitch.tv"),
    "Vimeo": ("vimeo.com","www.vimeo.com","player.vimeo.com"),
    "Reddit": ("reddit.com","www.reddit.com","old.reddit.com","redd.it","v.redd.it"),
    "SoundCloud": ("soundcloud.com","www.soundcloud.com","m.soundcloud.com","on.soundcloud.com"),
}
HOST_PLATFORM = {h:name for name, hosts in PLATFORMS.items() for h in hosts}
SITE_FALLBACK = dict(zip(PLATFORMS, ("▶️","🎵","📸","🎬","📺","🟠","📰","🔵","✖️","📌","🟣","🎞","💬","🎧")))

def site_icon_rows(text, entities):
    # Telegram entity offsets are UTF-16 code units, not Python character offsets.
    encoded = text.encode("utf-16-le")
    names = {platform_display(name, locale).casefold():name
             for name in PLATFORMS for locale in ("ru", "en")}
    names.update({name.casefold():name for name in PLATFORMS})
    result = {}
    for ent in entities:
        if ent.get("type") != "custom_emoji":
            continue
        offset, length = ent.get("offset"), ent.get("length")
        eid = ent.get("custom_emoji_id")
        if type(offset) is not int or type(length) is not int or offset < 0 or length <= 0 or (offset+length)*2 > len(encoded):
            continue
        if not isinstance(eid,str) or not re.fullmatch(r"[0-9]{1,25}",eid):
            continue
        try:
            before = encoded[:offset*2].decode("utf-16-le")
            alt = encoded[offset*2:(offset+length)*2].decode("utf-16-le")
            after = encoded[(offset+length)*2:].decode("utf-16-le")
        except UnicodeDecodeError:
            continue
        if "\n" in alt or len(alt) > 16:
            continue
        label = (before.rsplit("\n",1)[-1]+after.split("\n",1)[0]).strip().casefold()
        name = names.get(label)
        if name:
            result[name] = (eid,alt)
    return result

def configure_site_icons(uid, text, entities, locale="en"):
    found = site_icon_rows(text, entities)
    if not found:
        send(uid, tr(locale, "icons_help"))
        return
    with DB:
        DB.executemany("INSERT OR REPLACE INTO site_icons VALUES (?,?,?)",
                       [(name,eid,alt) for name,(eid,alt) in found.items()])
    count = DB.execute("SELECT COUNT(*) FROM site_icons").fetchone()[0]
    send(uid, tr(locale, "icons_saved", updated=len(found), count=count, total=len(PLATFORMS)))
    send_sites(uid, locale)

def sites_html(icons, locale="en"):
    blocks = ["<b>" + escape(tr(locale, "sites_title")) + "</b>", "", "<b>" + escape(tr(locale, "sites_video")) + "</b>"]
    for name in PLATFORMS:
        if name == "SoundCloud":
            blocks.extend(["", "<b>" + escape(tr(locale, "sites_audio")) + "</b>"])
        icon = escape(SITE_FALLBACK[name])
        if name in icons:
            eid, alt = icons[name]
            if re.fullmatch(r"[0-9]{1,25}",eid):
                icon = '<tg-emoji emoji-id="' + eid + '">' + escape(alt) + '</tg-emoji>'
        blocks.append(icon + " " + escape(platform_display(name, locale)))
    blocks.extend(["",tr(locale, "sites_prompt"),
                   tr(locale, "sites_caveat")])
    return "\n".join(blocks)

def send_sites(uid, locale="en"):
    icons = {name:(eid,alt) for name,eid,alt in DB.execute("SELECT platform,emoji_id,alt FROM site_icons")}
    try:
        api("sendMessage", chat_id=uid, text=sites_html(icons, locale), parse_mode="HTML")
    except ApiError as exc:
        # Retry only on explicit rejection, never on ambiguous network failure.
        if not str(exc).endswith(":400") or not icons:
            raise
        api("sendMessage", chat_id=uid, text=sites_html({}, locale), parse_mode="HTML")

EXTRACTORS = "youtube,TikTok,vm.tiktok,Instagram,vk,rutube,rutube:embed,Odnoklassniki,dzen.ru,facebook,facebook:reel,twitter,Pinterest,twitch:clips,twitch:vod,vimeo,Reddit,soundcloud"
MEDIA_RULES = {
    "TikTok": r"/(?:@[^/]+/video/\d+|t/[A-Za-z0-9]+|video/\d+)/?",
    "Instagram": r"/(?:p|reels?|tv)/[A-Za-z0-9_-]+/?",
    "VK": r"/(?:video|clip)-?\d+_\d+/?",
    "RuTube": r"/(?:video|play/embed)/[A-Za-z0-9_-]+/?",
    "Odnoklassniki": r"/(?:video|videoembed)/\d+/?",
    "Dzen": r"/(?:video/watch|a)/[A-Za-z0-9_-]+/?",
    "Facebook": r"/(?:watch/?|reel/\d+/?|(?:[^/]+/)?videos/(?:[^/]+/)?\d+/?|share/[vr]/[A-Za-z0-9_-]+/?)",
    "X (Twitter)": r"/(?:[^/]+/status/\d+(?:/video/1)?|i/web/status/\d+)/?",
    "Pinterest": r"/pin/\d+/?",
    "Twitch": r"/(?:videos/\d+|[^/]+/clip/[A-Za-z0-9_-]+)/?",
    "Vimeo": r"/(?:video/)?\d+(?:/[A-Za-z0-9]+)?/?",
    "Reddit": r"/r/[^/]+/comments/[A-Za-z0-9]+(?:/[^/]+)?/?",
    "SoundCloud": r"/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/?",
}
def platform_name(url):
    try:
        return HOST_PLATFORM.get(urlsplit(url).hostname, "")
    except ValueError:
        return ""

def normalize_url(text):
    text = text.strip()
    if not text or len(text) > 2048 or any(ord(ch) <= 32 or ord(ch) == 127 for ch in text) or "\\" in text:
        return None
    try:
        u = urlsplit(text)
        if u.scheme != "https" or u.username is not None or u.password is not None or u.port is not None:
            return None
        host = u.hostname
        platform = HOST_PLATFORM.get(host)
        if not platform or u.netloc.lower() != host:
            return None
        if platform == "YouTube":
            return youtube_url(text)
        # Native short-link extractors only; generic and arbitrary redirects are not enabled.
        if host in {"vm.tiktok.com","vt.tiktok.com","fb.watch","pin.it","on.soundcloud.com","redd.it","v.redd.it","clips.twitch.tv"}:
            valid = re.fullmatch(r"/[A-Za-z0-9_-]+/?", u.path)
        else:
            valid = re.fullmatch(MEDIA_RULES[platform], u.path)
        if not valid:
            return None
        if platform == "Facebook" and u.path.rstrip("/") == "/watch":
            ids = parse_qs(u.query).get("v", [])
            if len(ids) != 1 or not ids[0].isdigit():
                return None
        if platform == "SoundCloud" and u.path.split("/")[2] in {"sets","likes","tracks","reposts","albums"}:
            return None
        return urlunsplit(("https", host, u.path, u.query, ""))
    except ValueError:
        return None

def public_dns_preflight(url):
    # Defense in depth for the initial host only. Does not constrain redirects,
    # subsequent DNS answers, CDNs, ffmpeg or other extractor subprocess traffic.
    host = urlsplit(url).hostname
    if host not in HOST_PLATFORM:
        raise RuntimeError("nonpublic_address")
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        addresses = [ipaddress.ip_address(record[4][0].split("%")[0]) for record in records]
    except (OSError, ValueError):
        raise RuntimeError("nonpublic_address") from None
    if not addresses or any(not address.is_global or address.is_multicast or address.is_reserved
                            or (isinstance(address, ipaddress.IPv6Address) and
                                address.ipv4_mapped is not None and
                                not address.ipv4_mapped.is_global)
                            for address in addresses
                            if address not in ipaddress.ip_network("198.18.0.0/15")):
        raise RuntimeError("nonpublic_address")

def still_allowed(uid):
    if uid == OWNER:
        return True
    with sqlite3.connect(STATE_DIR / "access.sqlite3") as db:
        return db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone() is not None

def video_format(height):
    if height not in QUALITIES:
        raise ValueError("invalid quality")
    # Prefer AVC/AAC and never fall back to a video above the requested height.
    return (f"bv[height<={height}][ext=mp4][vcodec^=avc1]+ba[ext=m4a]"
            f"/b[height<={height}][ext=mp4]")

def positive(value):
    import math
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0

def estimate_format(fmt, duration):
    for key in ("filesize", "filesize_approx"):
        if positive(fmt.get(key)):
            return int(fmt[key])
    rate = fmt.get("tbr")
    if not positive(rate):
        rate = fmt.get("abr") if fmt.get("vcodec") == "none" else fmt.get("vbr") if fmt.get("acodec") == "none" else None
    if positive(rate) and positive(duration):
        return int(rate * 1000 * duration / 8)
    return None

def size_label(size, locale="en"):
    if size is None:
        return tr(locale, "size_unknown")
    if size >= 1024**3:
        return tr(locale, "size_gib", amount=size / 1024**3)
    return tr(locale, "size_mib", amount=size / 1024**2)

class ProbeRestricted(ValueError):
    pass

def quality_estimates(info):
    # yt-dlp returns formats sorted worst to best. Mirror video_format().
    duration = info.get("duration")
    if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
        raise ProbeRestricted("live")
    if not positive(duration) or duration > 1800:
        raise ProbeRestricted("duration")
    formats = list(reversed(info.get("formats") or []))
    def has_video(f):
        return f.get("vcodec") not in (None, "none")
    def has_audio(f):
        return f.get("acodec") not in (None, "none")
    audio = next((f for f in formats if not has_video(f) and has_audio(f) and f.get("ext") == "m4a"), None)
    options = {}
    seen = set()
    for height in QUALITIES:
        candidates = [f for f in formats if has_video(f) and f.get("ext") == "mp4"
                      and positive(f.get("height")) and f["height"] <= height]
        v = next((f for f in candidates if not has_audio(f) and str(f.get("vcodec")).startswith("avc1")), None)
        if v is not None and audio is not None:
            selected = (v, audio)
        else:
            v = next((f for f in candidates if has_audio(f)), None)
            if v is None:
                continue
            selected = (v,)
        key = tuple(f.get("format_id") for f in selected)
        if key in seen:
            continue
        seen.add(key)
        sizes = [estimate_format(f, duration) for f in selected]
        size = sum(sizes) if all(s is not None for s in sizes) else None
        options[str(height)] = (int(v["height"]), size)
    if any(has_audio(f) for f in formats):
        options["mp3"] = (None, int(duration * 128000 / 8) if positive(duration) else None)
    return options

def platform_formats(info):
    if info.get("_type") in {"playlist","multi_video"} or "entries" in info:
        raise ProbeRestricted("collection")
    if info.get("is_live") or info.get("live_status") in ("is_live","is_upcoming"):
        raise ProbeRestricted("live")
    duration = info.get("duration")
    if not positive(duration) or duration > 1800:
        raise ProbeRestricted("duration")
    formats = [f for f in reversed(info.get("formats") or [])
               if isinstance(f, dict) and not f.get("has_drm")
               and re.fullmatch(r"[A-Za-z0-9_.-]+", str(f.get("format_id","")))]
    def video(f): return f.get("vcodec") not in (None,"none")
    def audio(f): return f.get("acodec") not in (None,"none")
    def edge(f):
        h,w = f.get("height"), f.get("width")
        return int(min(h,w)) if positive(h) and positive(w) else int(h) if positive(h) else int(w) if positive(w) else None
    sound = next((f for f in formats if audio(f) and not video(f) and f.get("ext") == "m4a"),None)
    candidates = []
    for f in formats:
        if not video(f) or f.get("ext") != "mp4":
            continue
        if audio(f):
            candidates.append((f,))
        elif sound is not None:
            candidates.append((f,sound))
        elif not any(audio(g) for g in formats):
            candidates.append((f,))
    options, selectors, seen = {}, {}, set()
    for height in QUALITIES:
        available = [parts for parts in candidates if edge(parts[0]) is not None and edge(parts[0]) <= height]
        if not available:
            continue
        parts = max(available, key=lambda p: edge(p[0]))
        ids = "+".join(str(f["format_id"]) for f in parts)
        if ids in seen:
            continue
        seen.add(ids)
        sizes = [estimate_format(f,duration) for f in parts]
        size = sum(sizes) if all(s is not None for s in sizes) else None
        options[str(height)] = (edge(parts[0]), size)
        selectors[str(height)] = ids
    if not options and candidates:
        parts = next((p for p in candidates if edge(p[0]) is None),None)
        if parts is not None:
            sizes = [estimate_format(f,duration) for f in parts]
            options["auto"] = (None,sum(sizes) if all(s is not None for s in sizes) else None)
            selectors["auto"] = "+".join(str(f["format_id"]) for f in parts)
    if any(audio(f) for f in formats):
        options["mp3"] = (None,int(duration*128000/8) if positive(duration) else None)
    return options, selectors

def process_env(work):
    return {"PATH":"/opt/media-downloader/venv/bin:/usr/bin:/bin",
            "HOME":str(work), "TMPDIR":str(work), "LC_ALL":"C.UTF-8"}

def stop_process(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass
    # The leader may exit before a child; terminate the remaining group too.
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()

def progress_line(task, line):
    if line.startswith("MDPOST:") or line.startswith(("[Merger]", "[ExtractAudio]", "[VideoRemuxer]", "[Fixup")):
        with LOCK:
            if task.phase != "processing":
                phase(task, "processing")
        return
    if not line.startswith("MDPROG:"):
        return
    fields = line.removeprefix("MDPROG:").split("|")
    if len(fields) != 4:
        return
    def number(s):
        try:
            n = float(s)
            return n if positive(n) else None
        except ValueError:
            return None
    got, total, speed, eta = map(number, fields)
    if got is None:
        return
    line = tr(task.locale, "progress_stream", amount=got / 1024**2)
    if total is not None:
        pct = min(100, got / total * 100)
        line += tr(task.locale, "progress_total", amount=total / 1024**2, pct=pct)
        bar = int(pct / 10)
        line += "\n" + "█" * bar + "░" * (10-bar)
    if speed is not None:
        line += tr(task.locale, "progress_speed", amount=speed / 1024**2)
    if eta is not None:
        line += tr(task.locale, "progress_eta", minutes=int(eta)//60, seconds=int(eta)%60)
    with LOCK:
        task.progress = line

def work_usage(root):
    """Count regular files without following symlinks; fail closed on unusual entries."""
    total = entries = 0
    pending = [root]
    while pending:
        for entry in pending.pop().iterdir():
            entries += 1
            if entries > MAX_WORK_ENTRIES or entry.is_symlink():
                raise RuntimeError("work_limit")
            if entry.is_dir():
                pending.append(entry)
            elif entry.is_file():
                total += entry.stat().st_size
            else:
                raise RuntimeError("work_limit")
    return total

def check_work_budget(work, limit=MAX_JOB_BYTES):
    if work_usage(work) > limit or shutil.disk_usage(work).free < ACTIVE_RESERVE:
        raise RuntimeError("work_limit")

def check_spool_budget():
    if work_usage(SPOOL) > MAX_RETAINED_BYTES or shutil.disk_usage(SPOOL).free < MIN_FREE:
        raise RuntimeError("low_disk")

def run_process(task, cmd, work, timeout, output, track=False):
    check_cancel(task)
    deadline = time.monotonic() + timeout
    with output.open("wb") as out:
        with subprocess.Popen(cmd, cwd=work, env=process_env(work), stdout=out,
                              stderr=subprocess.STDOUT if track else subprocess.DEVNULL,
                              start_new_session=True) as proc:
            try:
                with output.open("rb") as reader:
                    tail = b""
                    next_budget_check = 0.0
                    while True:
                        check_cancel(task)
                        if time.monotonic() >= deadline:
                            raise RuntimeError("timeout")
                        now = time.monotonic()
                        if now >= next_budget_check:
                            check_work_budget(work)
                            next_budget_check = now + 1
                        if track:
                            chunk = reader.read(65536)
                            if chunk:
                                lines = (tail + chunk).split(b"\n")
                                tail = lines.pop()[-8192:]
                                for line in lines:
                                    progress_line(task, line.decode("utf-8", errors="replace"))
                        rc = proc.poll()
                        if rc is not None:
                            check_cancel(task)
                            if rc:
                                raise RuntimeError("extractor_failed")
                            check_work_budget(work)
                            return
                        task.cancel.wait(0.35)
            except BaseException:
                stop_process(proc)
                raise

def probe(task, work):
    cmd = [
        "/usr/bin/prlimit", "--fsize=16777216:16777216", "--",
        "/opt/media-downloader/venv/bin/yt-dlp",
        "--ignore-config", "--no-cache-dir", "--no-playlist", "--playlist-items", "1",
        "--use-extractors", EXTRACTORS,
        "--js-runtimes", "quickjs", "--socket-timeout", "15",
        "--retries", "1", "--no-warnings", "--skip-download",
        "--dump-single-json", "-f", "b/bv+ba/ba/bv", "--", task.url,
    ]
    output = work / "info.json"
    public_dns_preflight(task.url)
    run_process(task, cmd, work, 90, output)
    with output.open(encoding="utf-8") as f:
        info = json.load(f)
    if info.get("_type") in {"playlist","multi_video"} or "entries" in info:
        raise ProbeRestricted("collection")
    if task.platform == "YouTube":
        options = quality_estimates(info)
        selectors = {}
    else:
        options, selectors = platform_formats(info)
    task.selectors = selectors
    return {k:v for k,v in options.items() if v[1] is None or v[1] <= MAX_BYTES}

def download(task, work):
    if task.height not in QUALITIES:
        raise ValueError("invalid quality")
    if shutil.disk_usage(work).free < MIN_FREE:
        raise RuntimeError("low_disk")
    cmd = [
        "/usr/bin/prlimit", f"--fsize={MAX_BYTES}:{MAX_BYTES}", "--",
        "/opt/media-downloader/venv/bin/yt-dlp",
        "--ignore-config", "--no-cache-dir", "--no-playlist", "--playlist-items", "1",
        "--use-extractors", EXTRACTORS,
        "--js-runtimes", "quickjs", "--socket-timeout", "15",
        "--retries", "1", "--fragment-retries", "1",
        "--max-filesize", str(MAX_BYTES),
        "--match-filter", "duration <= 1800 & !is_live",
        "--newline", "--progress", "--progress-delta", "2", "--no-warnings", "--no-mtime",
        "--progress-template", "download:MDPROG:%(progress.downloaded_bytes)s|%(progress.total_bytes,progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s",
        "--progress-template", "postprocess:MDPOST:%(progress.status)s",
        "-o", str(work / "media.%(ext)s"),
    ]
    if task.audio:
        cmd += ["-f", "bestaudio/b", "-x", "--audio-format", "mp3", "--audio-quality", "128K"]
    else:
        cmd += ["-f", task.selected_format or video_format(task.height), "--merge-output-format", "mp4"]
    public_dns_preflight(task.url)
    run_process(task, cmd + ["--", task.url], work, 900, work / "progress.log", track=True)
    path = work / ("media.mp3" if task.audio else "media.mp4")
    if not path.is_file() or path.is_symlink() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise RuntimeError("file_missing_or_size")
    # Inspect the actual output, not merely extractor metadata. Unknown duration fails closed.
    report = work / "duration.json"
    run_process(task, ["/usr/bin/prlimit", "--fsize=1048576:1048576", "--",
                       "/usr/bin/ffprobe", "-v", "error", "-protocol_whitelist", "file",
                       "-show_entries", "format=duration", "-of", "json", str(path)],
                work, 30, report)
    with report.open(encoding="utf-8") as f:
        try:
            duration = float(json.load(f)["format"]["duration"])
        except (ValueError, KeyError, TypeError):
            raise ProbeRestricted("duration") from None
    if not positive(duration) or duration > 1800:
        raise ProbeRestricted("duration")
    return path

def upload(uid, path, audio):
    field = "audio" if audio else "video"
    method = "sendAudio" if audio else "sendVideo"
    params = {"chat_id":uid, field:path.resolve().as_uri()}
    if not audio:
        params["supports_streaming"] = True
    api(method, request_timeout=1200, **params)

def remove_work(work):
    # Only a direct, known work directory under our dedicated spool.
    if work.parent != SPOOL or work.is_symlink() or not re.fullmatch(r"(?:job|probe)-[a-zA-Z0-9_]{8}", work.name):
        raise RuntimeError("unsafe_cleanup_path")
    shutil.rmtree(work)

def sweep_orphans():
    # The single worker calls this only between jobs; never touch API state.
    cutoff = time.time() - RETAIN_SECONDS
    for work in SPOOL.iterdir():
        if not re.fullmatch(r"(?:job|probe)-[a-zA-Z0-9_]{8}", work.name) or work.is_symlink() or not work.is_dir():
            continue
        try:
            stamp = work.stat().st_mtime
            marker = work / ".upload-pending"
            if marker.exists():
                stamp = max(stamp, marker.lstat().st_mtime)
            if stamp < cutoff:
                remove_work(work)
        except OSError as exc:
            print("CLEANUP_ERROR=" + type(exc).__name__, flush=True)

def worker():
    last_sweep = 0
    while True:
        if time.monotonic() - last_sweep > 300 or last_sweep == 0:
            try:
                sweep_orphans()
            except Exception as exc:
                print("CLEANUP_ERROR=" + type(exc).__name__, flush=True)
            last_sweep = time.monotonic()
        try:
            task, kind = JOBS.get(timeout=5)
        except queue.Empty:
            continue
        work = None
        retain = False
        outcome, detail = "error", tr(task.locale, "job_error")
        options = None
        try:
            with LOCK:
                check_cancel(task)
                if task.phase != ("queued_probe" if kind == "probe" else "queued_download"):
                    raise Cancelled("stale")
                phase(task, "probing" if kind == "probe" else "downloading")
            if not still_allowed(task.uid):
                raise Cancelled("revoked")
            check_spool_budget()
            work = Path(tempfile.mkdtemp(prefix=kind+"-", dir=SPOOL))
            if kind == "probe":
                options = probe(task, work)
                outcome = "menu" if options else "error"
                detail = "" if options else tr(task.locale, "no_formats")
            else:
                path = download(task, work)
                with LOCK:
                    check_cancel(task)
                    if not still_allowed(task.uid):
                        raise Cancelled("revoked")
                    (work / ".upload-pending").touch()
                    retain = True
                    phase(task, "uploading")
                file_bytes = path.stat().st_size
                upload(task.uid, path, task.audio)
                retain = False
                outcome, detail = "done", tr(task.locale, "sent", amount=file_bytes / 1024**2)
        except Cancelled:
            outcome, detail = "cancelled", ""
        except ProbeRestricted:
            outcome, detail = "error", tr(task.locale, "restricted")
        except Exception as exc:
            print("JOB_ERROR=" + (str(exc) if isinstance(exc, ApiError) else type(exc).__name__), flush=True)
            if retain:
                outcome, detail = "uncertain", tr(task.locale, "uncertain")
            elif isinstance(exc, RuntimeError) and str(exc) in ("low_disk", "work_limit"):
                detail = tr(task.locale, "low_disk")
            elif isinstance(exc, RuntimeError) and str(exc) == "nonpublic_address":
                detail = tr(task.locale, "nonpublic_address")
            elif kind == "probe":
                detail = tr(task.locale, "probe_error")
        finally:
            if work is not None:
                if retain:
                    try:
                        (work / ".upload-pending").touch()
                    except OSError:
                        pass
                else:
                    try:
                        remove_work(work)
                        if outcome == "done":
                            detail += tr(task.locale, "cleaned")
                    except Exception as exc:
                        print("CLEANUP_ERROR=" + type(exc).__name__, flush=True)
                        detail += tr(task.locale, "cleanup_deferred")
            with LOCK:
                if outcome == "menu":
                    if task.cancel.is_set():
                        outcome = "cancelled"
                    else:
                        task.options = options
                        if task.auto_audio:
                            if "mp3" in options and not JOBS.full():
                                task.audio = True
                                outcome = "queued_download"
                                JOBS.put_nowait((task, "job"))
                            else:
                                outcome, detail = "error", tr(task.locale, "mp3_unavailable")
                phase(task, outcome, detail)
            JOBS.task_done()

def button(label, data, style):
    return {"text": label, "callback_data": data, "style": style}

def card_view(task):
    with LOCK:
        p = task.phase
        elapsed = max(0, int(time.monotonic() - task.since))
        elapsed = (elapsed // 4) * 4
        rows = []
        cancel = [button(tr(task.locale, "cancel_button"), f"q:{task.code}:cancel", "danger")]
        titles = {
            "queued_probe":tr(task.locale, "phase_queued_probe"),
            "probing":tr(task.locale, "phase_probing"),
            "menu":tr(task.locale, "phase_menu"),
            "queued_download":tr(task.locale, "phase_queued_download"),
            "downloading":tr(task.locale, "phase_downloading"),
            "processing":tr(task.locale, "phase_processing"),
            "uploading":tr(task.locale, "phase_uploading"),
            "done":tr(task.locale, "phase_done"),
            "cancelled":tr(task.locale, "phase_cancelled"),
            "expired":tr(task.locale, "phase_expired"),
            "error":tr(task.locale, "phase_error"),
            "uncertain":tr(task.locale, "phase_uncertain"),
        }
        title = titles[p]
        lines = []
        groups = []
        if p == "menu":
            lines = [tr(task.locale, "estimate_help"), tr(task.locale, "menu_ttl")]
            for heading, values, style in (
                (tr(task.locale, "group_low"), ("144","240","360"), "success"),
                (tr(task.locale, "group_high"), ("480","720","1080","auto"), "danger"),
                (tr(task.locale, "group_audio"), ("mp3",), "primary"),
            ):
                group = []
                for value in values:
                    if value not in task.options:
                        continue
                    height, size = task.options[value]
                    label = "MP3" if value == "mp3" else tr(task.locale, "source_video") if value == "auto" else f"{height}p"
                    if height == 720:
                        label += " HD"
                    elif height == 1080:
                        label += " Full HD"
                    group.append([button(label + " · " + size_label(size, task.locale), f"q:{task.code}:{value}", style)])
                if group:
                    groups.append((heading, group))
                    rows.extend(group)
            rows.append(cancel)
            groups.append(("", [cancel]))
        elif p in TERMINAL:
            lines = [task.detail] if task.detail else []
            if p == "cancelled":
                lines.append(tr(task.locale, "stopped"))
            if p == "expired":
                lines.append(tr(task.locale, "send_again"))
        else:
            if task.audio is not None:
                lines.append("MP3" if task.audio else (tr(task.locale, "selected_format") if task.selected_format else tr(task.locale, "height_limit", height=task.height)))
            lines.append(tr(task.locale, "elapsed", minutes=elapsed//60, seconds=elapsed%60))
            if p == "downloading" and task.progress:
                lines.extend(task.progress.splitlines())
            if task.cancel.is_set() and p in CANCELLABLE:
                lines.append(tr(task.locale, "cancel_pending"))
            elif p in CANCELLABLE:
                rows.append(cancel)
                groups.append(("", [cancel]))
            if p == "uploading":
                lines.append(tr(task.locale, "upload_warning"))
        if task.platform:
            lines.insert(0, platform_display(task.platform, task.locale))
        plain = "\n".join([title] + lines)
        html = "<h3>" + escape(title) + "</h3>"
        for line in lines:
            for part in line.splitlines():
                html += "<p>" + escape(part) + "</p>"
        for heading, group in groups:
            if heading:
                html += "<h4>" + escape(heading) + "</h4>"
            for row in group:
                html += "<tg-button-row>" + "".join(
                    '<tg-button type="callback_data" data="' + escape(b["callback_data"], quote=True)
                    + '" style="' + escape(b["style"], quote=True) + '">'
                    + escape(b["text"]) + "</tg-button>" for b in row
                ) + "</tg-button-row>"
        return plain, html, rows, p

def rejected(exc):
    return isinstance(exc, ApiError) and str(exc).rsplit(":", 1)[-1] in {"400","404","501"}

def render(task, force=False):
    plain, html, rows, p = card_view(task)
    signature = (plain, html)
    now = time.monotonic()
    if not force and (signature == task.last or now - task.last_edit < EDIT_INTERVAL):
        return task.last == signature
    task.last_edit = now
    common = {"chat_id":task.uid, "request_timeout":8}
    if task.message_id is not None:
        common["message_id"] = task.message_id
    if task.rich:
        try:
            result = api("sendRichMessage" if task.message_id is None else "editMessageText",
                         **common, rich_message={"html":html})
            if task.message_id is None:
                task.message_id = result["message_id"]
            task.last = signature
            return True
        except ApiError as exc:
            if not rejected(exc) or task.message_id is not None:
                raise
            task.rich = False
    def classic():
        markup = rows if task.styled else [[{k:v for k,v in b.items() if k != "style"} for b in row] for row in rows]
        return api("sendMessage" if task.message_id is None else "editMessageText",
                   **common, text=plain, reply_markup={"inline_keyboard":markup})
    try:
        result = classic()
    except ApiError as exc:
        if not rejected(exc) or not task.styled:
            raise
        task.styled = False
        result = classic()
    if task.message_id is None:
        task.message_id = result["message_id"]
    task.last = signature
    return True

def request_quality(uid, url, audio=None, locale="en"):
    if uid in TASKS:
        send(uid, tr(locale, "busy"))
        return
    if JOBS.full() or len(TASKS) >= MENU_LIMIT:
        send(uid, tr(locale, "queue_full"))
        return
    task = Task(uid, url, locale=locale)
    task.auto_audio = audio is True
    render(task, force=True)
    TASKS[uid] = task
    JOBS.put_nowait((task, "probe"))

def tick():
    for uid, task in list(TASKS.items()):
        with LOCK:
            if task.phase == "menu" and time.monotonic() - task.since >= MENU_TTL:
                phase(task, "expired")
            p = task.phase
        try:
            if render(task) and p in TERMINAL:
                TASKS.pop(uid, None)
        except ApiError as exc:
            print("CARD_ERROR=" + str(exc), flush=True)
            # If the user deleted the terminal card, do not keep the slot forever.
            if p in TERMINAL and time.monotonic() - task.since > 60:
                TASKS.pop(uid, None)

def handle_callback(query):
    user = query.get("from", {})
    msg = query.get("message", {})
    chat = msg.get("chat", {})
    uid, qid = user.get("id"), query.get("id")
    if not isinstance(qid, str):
        return
    def answer(text):
        try:
            api("answerCallbackQuery", request_timeout=5, callback_query_id=qid, text=text)
        except ApiError:
            pass
    if (chat.get("type") != "private" or user.get("is_bot")
        or not isinstance(uid, int) or uid <= 0 or chat.get("id") != uid or not allowed(uid)):
        answer(tr(detect_locale(user.get("language_code")), "no_access"))
        return
    locale = user_locale(uid, user.get("language_code"))
    data = query.get("data")
    if data in ("lang:ru", "lang:en", "lang:auto"):
        locale = choose_language(uid, data.split(":")[1], user.get("language_code"))
        answer(tr(locale, "language_saved"))
        send(uid, tr(locale, "language_saved"))
        return
    match = re.fullmatch(r"q:([A-Za-z0-9_-]{16}):(144|240|360|480|720|1080|auto|mp3|cancel)", data) if isinstance(data, str) else None
    task = TASKS.get(uid)
    if not match or not task or match[1] != task.code or msg.get("message_id") != task.message_id:
        answer(tr(locale, "menu_expired"))
        return
    choice = match[2]
    with LOCK:
        if choice == "cancel":
            response = tr(locale, "cancel_requested") if stop_task(task) else tr(locale, "too_late")
        elif task.phase != "menu" or task.cancel.is_set() or time.monotonic() - task.since >= MENU_TTL or choice not in task.options:
            response = tr(locale, "menu_expired")
        elif JOBS.full():
            response = tr(locale, "queue_retry")
        else:
            task.audio = choice == "mp3"
            task.height = 1080 if task.audio or choice == "auto" else int(choice)
            task.selected_format = task.selectors.get(choice)
            phase(task, "queued_download")
            JOBS.put_nowait((task, "job"))
            response = tr(locale, "queued")
    answer(response)

def handle(update):
    if "callback_query" in update:
        handle_callback(update["callback_query"])
        return
    msg = update.get("message", {})
    user, chat = msg.get("from", {}), msg.get("chat", {})
    uid, text = user.get("id"), msg.get("text")
    if (chat.get("type") != "private" or user.get("is_bot")
        or not isinstance(uid, int) or uid <= 0 or chat.get("id") != uid
        or not isinstance(text, str)):
        return
    parts = text.strip().split(maxsplit=1)
    if not parts:
        return
    locale = user_locale(uid, user.get("language_code")) if allowed(uid) else detect_locale(user.get("language_code"))
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    if cmd == "/start" and not allowed(uid):
        if re.fullmatch(r"[A-Za-z0-9_-]{32}", arg):
            with DB:
                redeemed = DB.execute(
                    "DELETE FROM invites WHERE hash=? AND expires>?",
                    (digest(arg), int(time.time()))).rowcount
                if redeemed:
                    DB.execute("INSERT OR IGNORE INTO users VALUES (?)", (uid,))
        if not allowed(uid):
            send(uid, tr(locale, "invite_only"))
            return
    if not allowed(uid):
        send(uid, tr(locale, "invite_only"))
        return
    if cmd == "/start":
        menu = tr(locale, "welcome")
        if uid == OWNER:
            menu += tr(locale, "owner_menu")
        send(uid, menu)
    elif cmd == "/language":
        if arg.lower() in ("ru", "en", "auto"):
            locale = choose_language(uid, arg.lower(), user.get("language_code"))
            send(uid, tr(locale, "language_saved"))
        else:
            api("sendMessage", chat_id=uid, text=tr(locale, "choose_language"),
                reply_markup={"inline_keyboard": [[{"text":"🇷🇺 Русский", "callback_data":"lang:ru"},
                                                  {"text":"🇬🇧 English", "callback_data":"lang:en"}],
                                                 [{"text":tr(locale,"auto_language"), "callback_data":"lang:auto"}]]})
    elif cmd == "/sites":
        send_sites(uid, locale)
    elif uid == OWNER and cmd == "/siteicons":
        configure_site_icons(uid, text, msg.get("entities") or [], locale)
    elif uid == OWNER and cmd == "/invite":
        code = secrets.token_urlsafe(24)
        with DB:
            DB.execute("DELETE FROM invites WHERE expires<=?", (int(time.time()),))
            if DB.execute("SELECT COUNT(*) FROM invites").fetchone()[0] >= MAX_PENDING_INVITES:
                send(uid, tr(locale, "invite_limit"))
                return
            DB.execute("INSERT INTO invites VALUES (?,?)", (digest(code), int(time.time())+7*86400))
        send(uid, tr(locale, "invite_prefix") + BOT + "?start=" + code)
    elif uid == OWNER and cmd == "/users":
        if arg and not re.fullmatch(r"[0-9]{1,18}", arg):
            send(uid, tr(locale, "users_usage"))
            return
        after = int(arg or 0)
        rows = DB.execute("SELECT id FROM users WHERE id>? ORDER BY id LIMIT 41", (after,)).fetchall()
        count = DB.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        listing = "\n".join(str(row[0]) for row in rows[:40]) or tr(locale, "no_users")
        if len(rows) > 40:
            listing += tr(locale, "next_page") + str(rows[39][0])
        send(uid, tr(locale, "users_list", owner=OWNER, count=count, listing=listing))
    elif uid == OWNER and cmd == "/revoke":
        if arg == "invites":
            with DB:
                DB.execute("DELETE FROM invites")
            send(uid, tr(locale, "revoked_invites"))
        elif re.fullmatch(r"[0-9]{1,18}", arg) and int(arg) != OWNER:
            with DB:
                removed = DB.execute("DELETE FROM users WHERE id=?", (int(arg),)).rowcount
                DB.execute("DELETE FROM languages WHERE uid=?", (int(arg),))
            if removed and int(arg) in TASKS:
                stop_task(TASKS[int(arg)])
            send(uid, tr(locale, "revoked") if removed else tr(locale, "user_missing"))
        else:
            send(uid, tr(locale, "revoke_usage"))
    elif uid == OWNER and cmd == "/status":
        send(uid, tr(locale, "status", queued=JOBS.qsize()))
    else:
        url = normalize_url(arg if cmd == "/mp3" else text)
        if url:
            if cmd == "/mp3":
                request_quality(uid, url, True, locale=locale)
            else:
                request_quality(uid, url, locale=locale)
        else:
            send(uid, tr(locale, "url_help"))

def main():
    if api("getMe")["username"].lower() != BOT.lower():
        raise RuntimeError("Unexpected bot identity")
    row = DB.execute("SELECT value FROM state WHERE key='local_offset'").fetchone()
    offset = row[0] if row else 0
    SPOOL.mkdir(mode=0o700, exist_ok=True)
    lockfile = (STATE_DIR / ".worker.lock").open("a")
    fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
    threading.Thread(target=worker, daemon=True).start()
    print("SITES_UI_READY", flush=True)
    while True:
        try:
            tick()
            updates = api("getUpdates", offset=offset, timeout=2 if TASKS else 20, allowed_updates=["message", "callback_query"])
            for update in updates:
                offset = update["update_id"] + 1
                with DB:
                    DB.execute("INSERT OR REPLACE INTO state VALUES ('local_offset',?)", (offset,))
                try:
                    handle(update)
                except Exception as exc:
                    print("HANDLER_ERROR=" + type(exc).__name__, flush=True)
        except Exception as exc:
            print("POLL_ERROR=" + (str(exc) if isinstance(exc, ApiError) else type(exc).__name__), flush=True)
            time.sleep(5)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit("STARTUP_ERROR=" + type(exc).__name__)
