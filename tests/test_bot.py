#!/usr/bin/env python3
"""Offline tests, no network, no production database, no credentials."""
import importlib.util
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from string import Formatter

source = Path(sys.argv.pop(1)).resolve()
spec = importlib.util.spec_from_file_location("staged", source)
bot = importlib.util.module_from_spec(spec)
memory_db = sqlite3.connect(":memory:")
with patch.dict(os.environ, {"BOT_TOKEN":"test", "OWNER_ID":"123", "BOT_USERNAME":"ExampleMediaBot"}), patch("sqlite3.connect", return_value=memory_db):
    spec.loader.exec_module(bot)

class Tests(unittest.TestCase):
    def setUp(self):
        bot.TASKS.clear()
        with bot.DB:
            for table in ("users", "invites", "languages", "site_icons"):
                bot.DB.execute("DELETE FROM " + table)
        while not bot.JOBS.empty():
            bot.JOBS.get_nowait()
            bot.JOBS.task_done()

    def test_configured_invitation_identity(self):
        update = {"message":{"from":{"id":123},"chat":{"id":123,"type":"private"},"text":"/invite"}}
        with patch.object(bot, "send") as send:
            bot.handle(update)
        self.assertIn("https://t.me/ExampleMediaBot?start=", send.call_args.args[1])
        with bot.DB:
            bot.DB.execute("DELETE FROM invites")

    def test_wrong_bot_identity(self):
        with patch.object(bot, "api", return_value={"username":"AnotherBot"}):
            with self.assertRaisesRegex(RuntimeError, "Unexpected bot identity"):
                bot.main()

    @staticmethod
    def message(uid, text, language="en", chat_type="private"):
        return {"message": {"from": {"id": uid, "language_code": language},
                            "chat": {"id": uid, "type": chat_type}, "text": text}}

    def test_catalog_parity(self):
        for key, pair in bot.MESSAGES.items():
            with self.subTest(key=key):
                self.assertEqual(set(pair), {"ru", "en"})
                fields = lambda value: {f for _, f, _, _ in Formatter().parse(value) if f is not None}
                self.assertEqual(fields(pair["ru"]), fields(pair["en"]))
                self.assertEqual(bot.tr("unsupported", key, **{f: 1 for f in fields(pair["en"])}),
                                 bot.tr("en", key, **{f: 1 for f in fields(pair["en"])}))

    def test_locale_detection(self):
        for code in ("ru", "RU", "ru-RU", "ru_CY"):
            self.assertEqual(bot.detect_locale(code), "ru")
        for code in ("en", "de", "fi", "", None, 123):
            self.assertEqual(bot.detect_locale(code), "en")

    def test_language_command_and_reset(self):
        with patch.object(bot, "send") as send:
            bot.handle(self.message(123, "/language en", "ru-RU"))
            self.assertEqual(bot.user_locale(123, "ru"), "en")
            self.assertIn("Language saved", send.call_args.args[1])
            bot.handle(self.message(123, "/start", "ru"))
            self.assertIn("Access granted", send.call_args.args[1])
            bot.handle(self.message(123, "/language auto", "ru"))
            self.assertEqual(bot.user_locale(123, "ru"), "ru")
            self.assertIn("Язык сохранён", send.call_args.args[1])
        self.assertIsNone(bot.DB.execute("SELECT locale FROM languages WHERE uid=123").fetchone())

    def test_language_buttons_authorization(self):
        with patch.object(bot, "api", return_value=True) as api:
            bot.handle(self.message(123, "/language", "en"))
            rows = api.call_args.kwargs["reply_markup"]["inline_keyboard"]
            self.assertEqual([b["callback_data"] for row in rows for b in row],
                             ["lang:ru", "lang:en", "lang:auto"])
            query = {"id":"q", "from":{"id":456,"language_code":"ru"},
                     "message":{"chat":{"type":"private","id":456},"message_id":7},
                     "data":"lang:en"}
            bot.handle_callback(query)
            self.assertEqual(api.call_args.kwargs["text"], "Нет доступа.")
            self.assertIsNone(bot.DB.execute("SELECT locale FROM languages WHERE uid=456").fetchone())
            query["from"]["id"] = 123
            query["message"]["chat"]["id"] = 123
            bot.handle_callback(query)
            self.assertEqual(bot.user_locale(123, "ru"), "en")

    def test_unauthorized_language_and_invites(self):
        with patch.object(bot, "send") as send:
            bot.handle(self.message(456, "/language ru", "en"))
            self.assertIn("invitation", send.call_args.args[1])
            self.assertFalse(bot.allowed(456))
            self.assertIsNone(bot.DB.execute("SELECT locale FROM languages WHERE uid=456").fetchone())
            code = "A" * 32
            with bot.DB:
                bot.DB.execute("INSERT INTO invites VALUES (?,?)", (bot.digest(code), int(time.time())+600))
            bot.handle(self.message(456, "/start " + code, "ru"))
            self.assertTrue(bot.allowed(456))
            self.assertIn("Доступ разрешён", send.call_args.args[1])
            bot.handle(self.message(457, "/start " + code, "en"))
            self.assertFalse(bot.allowed(457))
            self.assertIn("invitation", send.call_args.args[1])
            bot.handle(self.message(456, "/language en", "ru"))
            bot.handle(self.message(123, "/revoke 456", "en"))
            self.assertFalse(bot.allowed(456))
            self.assertIsNone(bot.DB.execute("SELECT locale FROM languages WHERE uid=456").fetchone())

    def test_language_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            db_path = Path(d) / "language-test.sqlite3"
            with sqlite3.connect(db_path) as db:
                db.execute("CREATE TABLE languages (uid INTEGER PRIMARY KEY, locale TEXT NOT NULL)")
                with patch.object(bot, "DB", db):
                    self.assertEqual(bot.choose_language(123, "ru", "en"), "ru")
            db.close()
            with sqlite3.connect(db_path) as reopened:
                with patch.object(bot, "DB", reopened):
                    self.assertEqual(bot.user_locale(123, "en"), "ru")
            reopened.close()

    def test_independent_task_languages(self):
        with bot.DB:
            bot.DB.execute("INSERT INTO users VALUES (456)")
        with patch.object(bot, "render", return_value=True):
            bot.handle(self.message(123, "https://youtu.be/Example_123", "ru"))
            bot.handle(self.message(456, "https://vkvideo.ru/video-123_456", "en"))
        ru, en = bot.TASKS[123], bot.TASKS[456]
        self.assertEqual((ru.locale, en.locale), ("ru", "en"))
        for task in (ru, en):
            bot.phase(task, "downloading")
            bot.progress_line(task, "MDPROG:1048576|2097152|1048576|1")
        self.assertIn("Скорость", bot.card_view(ru)[0])
        self.assertIn("Speed", bot.card_view(en)[0])
        self.assertIn("VK", bot.card_view(en)[0])
        bot.choose_language(123, "en")
        self.assertEqual(ru.locale, "ru")
        self.assertEqual(bot.user_locale(123, "ru"), "en")

    def test_localized_sites_and_card(self):
        self.assertIn("ВКонтакте", bot.sites_html({}, "ru"))
        self.assertIn("Supported platforms", bot.sites_html({}, "en"))
        self.assertIn("VK", bot.sites_html({}, "en"))
        self.assertNotIn("ВКонтакте", bot.sites_html({}, "en"))
        for locale, cancel, unit in (("ru", "Отмена", "МиБ"), ("en", "Cancel", "MiB")):
            task = bot.Task(123, "https://vkvideo.ru/video-123_456", locale=locale)
            task.options = {"720":(720,1048576), "mp3":(None,None)}
            bot.phase(task, "menu")
            plain, html, rows, _ = bot.card_view(task)
            self.assertIn(unit, html)
            self.assertIn(cancel, rows[-1][0]["text"])
            self.assertEqual(rows[0][0]["callback_data"], f"q:{task.code}:720")
            self.assertIn(bot.tr(locale, "phase_menu"), plain)
            self.assertIn(bot.tr(locale, "phase_menu"), html)
            with patch.object(bot, "api", side_effect=[bot.ApiError("sendRichMessage:404"), {"message_id":8}]) as api:
                bot.render(task, force=True)
                self.assertEqual(api.call_args.kwargs["text"], plain)
                self.assertIn(cancel, api.call_args.kwargs["reply_markup"]["inline_keyboard"][-1][0]["text"])

    def test_worker_outcome_languages(self):
        class EndWorker(Exception):
            pass
        for locale in ("ru", "en"):
            with self.subTest(locale=locale), tempfile.TemporaryDirectory() as d:
                task = bot.Task(123, "https://youtu.be/Example_123", audio=True, locale=locale)
                bot.JOBS.put_nowait((task, "job"))
                real_get = bot.JOBS.get
                def next_job(*args, **kwargs):
                    if bot.JOBS.empty():
                        raise EndWorker()
                    return real_get(*args, **kwargs)
                def fake_download(task, work):
                    path = work / "media.mp3"
                    path.write_bytes(b"test")
                    return path
                with patch.object(bot, "SPOOL", Path(d)), patch.object(bot, "still_allowed", return_value=True), \
                     patch.object(bot, "check_spool_budget"), \
                     patch.object(bot, "download", side_effect=fake_download), patch.object(bot, "upload"), \
                     patch.object(bot.JOBS, "get", side_effect=next_job):
                    with self.assertRaises(EndWorker):
                        bot.worker()
                self.assertEqual(task.phase, "done")
                self.assertIn(bot.tr(locale, "cleaned"), task.detail)
                self.assertIn(bot.tr(locale, "sent", amount=4/1024**2), task.detail)
                self.assertEqual(list(Path(d).iterdir()), [])

    def test_public_dns_preflight(self):
        def answer(address):
            return [(2, 1, 6, "", (address, 443))]
        url = "https://youtu.be/Example_123"
        for address in ("127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254",
                        "100.64.0.1", "224.0.0.1", "::1", "fc00::1", "::ffff:192.168.1.1"):
            with self.subTest(address=address), patch.object(bot.socket, "getaddrinfo", return_value=answer(address)):
                with self.assertRaisesRegex(RuntimeError, "nonpublic_address"):
                    bot.public_dns_preflight(url)
        with patch.object(bot.socket, "getaddrinfo", return_value=answer("8.8.8.8")):
            bot.public_dns_preflight(url)
        for address in ("198.18.0.1", "198.19.255.254"):
            with self.subTest(address=address), patch.object(bot.socket, "getaddrinfo", return_value=answer(address)):
                bot.public_dns_preflight(url)
        for address in ("127.0.0.1", "192.168.1.1", "198.51.100.1"):
            with self.subTest(address=address), patch.object(bot.socket, "getaddrinfo", return_value=answer("198.18.0.33")+answer(address)):
                with self.assertRaisesRegex(RuntimeError, "nonpublic_address"):
                    bot.public_dns_preflight(url)
        with patch.object(bot.socket, "getaddrinfo", return_value=answer("8.8.8.8")+answer("127.0.0.1")):
            with self.assertRaisesRegex(RuntimeError, "nonpublic_address"):
                bot.public_dns_preflight(url)

    def test_spool_and_work_budgets(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "fixture").write_bytes(b"12345")
            self.assertEqual(bot.work_usage(root), 5)
            with self.assertRaisesRegex(RuntimeError, "work_limit"):
                bot.check_work_budget(root, limit=4)
            with patch.object(bot, "SPOOL", root), patch.object(bot, "MAX_RETAINED_BYTES", 4):
                with self.assertRaisesRegex(RuntimeError, "low_disk"):
                    bot.check_spool_budget()
            (root / "link").symlink_to(root / "fixture")
            with self.assertRaisesRegex(RuntimeError, "work_limit"):
                bot.work_usage(root)

    def test_unknown_duration_rejected(self):
        for data in ({}, {"duration":None}, {"duration":0}, {"duration":1801}):
            for fn in (bot.quality_estimates, bot.platform_formats):
                with self.subTest(data=data, fn=fn.__name__):
                    with self.assertRaises(bot.ProbeRestricted):
                        fn(data)

    def test_actual_duration_checked_before_upload(self):
        task = bot.Task(123, "https://youtu.be/Example_123", audio=True)
        for seconds, accepted in (("60", True), ("1801", False), ("N/A", False)):
            with self.subTest(seconds=seconds), tempfile.TemporaryDirectory() as d:
                work = Path(d)
                def process(task, cmd, work, timeout, output, track=False):
                    if "/usr/bin/ffprobe" in cmd:
                        output.write_text('{"format":{"duration":"' + seconds + '"}}')
                    else:
                        (work / "media.mp3").write_bytes(b"test")
                with patch.object(bot, "run_process", side_effect=process), patch.object(bot, "public_dns_preflight"), patch.object(bot, "MIN_FREE", 0):
                    if accepted:
                        self.assertEqual(bot.download(task, work), work / "media.mp3")
                    else:
                        with self.assertRaises(bot.ProbeRestricted):
                            bot.download(task, work)

    def test_pending_invite_cap_and_expiry(self):
        with patch.object(bot, "MAX_PENDING_INVITES", 1), patch.object(bot, "send") as send:
            bot.handle(self.message(123, "/invite"))
            bot.handle(self.message(123, "/invite"))
            self.assertIn("Too many unused invitations", send.call_args.args[1])
            self.assertEqual(bot.DB.execute("SELECT COUNT(*) FROM invites").fetchone()[0], 1)
            with bot.DB:
                bot.DB.execute("UPDATE invites SET expires=0")
            bot.handle(self.message(123, "/invite"))
            self.assertIn("https://t.me/ExampleMediaBot?start=", send.call_args.args[1])

    def test_sites_layout(self):
        html = bot.sites_html({"YouTube":("12345","▶️")})
        self.assertIn('<tg-emoji emoji-id="12345">▶️</tg-emoji> YouTube',html)
        for name in bot.PLATFORMS:
            self.assertTrue(any(line.endswith(" "+name) for line in html.splitlines()))
        self.assertEqual(html.count("SoundCloud"),1)

    def test_site_icon_utf16(self):
        text = "/siteicons\n😀 YouTube\n🎵 TikTok"
        entities = []
        for symbol,eid in [("😀","12345"),("🎵","67890")]:
            start = text.index(symbol)
            entities.append({"type":"custom_emoji","offset":len(text[:start].encode("utf-16-le"))//2,
                             "length":len(symbol.encode("utf-16-le"))//2,"custom_emoji_id":eid})
        self.assertEqual(bot.site_icon_rows(text,entities),{"YouTube":("12345","😀"),"TikTok":("67890","🎵")})
        self.assertEqual(bot.site_icon_rows(text,[]),{})

    def test_site_fallback(self):
        with bot.DB:
            bot.DB.execute("INSERT OR REPLACE INTO site_icons VALUES (?,?,?)",("YouTube","12345","▶️"))
        try:
            with patch.object(bot,"api",side_effect=[bot.ApiError("sendMessage:400"),True]) as api:
                bot.send_sites(123)
                self.assertEqual(api.call_count,2)
                self.assertNotIn("tg-emoji",api.call_args.kwargs["text"])
        finally:
            with bot.DB:
                bot.DB.execute("DELETE FROM site_icons")

    def test_platform_urls(self):
        examples = {
            "YouTube":"https://youtu.be/Example_123",
            "TikTok":"https://www.tiktok.com/@demo/video/12345",
            "Instagram":"https://www.instagram.com/reel/Example123/",
            "VK":"https://vkvideo.ru/video-123_456",
            "RuTube":"https://rutube.ru/video/0123456789abcdef0123456789abcdef/",
            "Odnoklassniki":"https://ok.ru/video/123456",
            "Dzen":"https://dzen.ru/video/watch/example123",
            "Facebook":"https://www.facebook.com/watch/?v=123456",
            "X (Twitter)":"https://x.com/demo/status/123456",
            "Pinterest":"https://www.pinterest.com/pin/123456/",
            "Twitch":"https://clips.twitch.tv/ExampleClip",
            "Vimeo":"https://vimeo.com/123456",
            "Reddit":"https://www.reddit.com/r/demo/comments/abc123/example/",
            "SoundCloud":"https://soundcloud.com/demo/example-track",
        }
        self.assertEqual(set(examples),set(bot.PLATFORMS))
        for name,url in examples.items():
            with self.subTest(name=name):
                self.assertIsNotNone(bot.normalize_url(url))
                self.assertEqual(bot.platform_name(bot.normalize_url(url)),name)

    def test_url_rejections(self):
        for url in [
            "http://www.youtube.com/watch?v=Example_123",
            "https://127.0.0.1/",
            "https://192.168.1.1/",
            "https://youtube.com.evil.example/watch?v=Example_123",
            "https://youtube.com@evil.example/watch?v=Example_123",
            "https://evil@youtube.com/watch?v=Example_123",
            "https://youtube.com:443/watch?v=Example_123",
            "https://www.youtube.com/playlist?list=abc",
            "https://soundcloud.com/demo/sets/collection",
            "https://www.instagram.com/demo/",
            "https://www.twitch.tv/demo",
            "https://rutube.ru/channel/123/",
        ]:
            with self.subTest(url=url):
                self.assertIsNone(bot.normalize_url(url))

    def test_portrait_and_audio_options(self):
        info = {"duration":60,"formats":[
            {"format_id":"low","ext":"mp4","width":360,"height":640,"vcodec":"avc1","acodec":"aac","filesize":1000000},
            {"format_id":"high","ext":"mp4","width":1080,"height":1920,"vcodec":"avc1","acodec":"aac","filesize":5000000},
        ]}
        options, selectors = bot.platform_formats(info)
        self.assertEqual(options["360"],(360,1000000))
        self.assertEqual(options["1080"],(1080,5000000))
        self.assertEqual(selectors["1080"],"high")
        self.assertEqual(options["mp3"],(None,960000))
        options, selectors = bot.platform_formats({"duration":60,"formats":[
            {"format_id":"audio","ext":"mp3","vcodec":"none","acodec":"mp3","filesize":960000}
        ]})
        self.assertEqual(set(options),{"mp3"})
        self.assertEqual(selectors,{})

    def test_reject_collections_and_live(self):
        for data in [{"_type":"playlist","entries":[]},{"is_live":True},{"duration":1801}]:
            with self.assertRaises(bot.ProbeRestricted):
                bot.platform_formats(data)

    def test_colors(self):
        task = bot.Task(123, "test")
        task.options = {str(h):(h, 1048576) for h in bot.QUALITIES}
        task.options["mp3"] = (None, None)
        bot.phase(task, "menu")
        plain, html, rows, phase = bot.card_view(task)
        self.assertEqual([r[0]["style"] for r in rows],
                         ["success"]*3+["danger"]*3+["primary","danger"])
        self.assertIn("1.0 MiB", html)
        self.assertNotIn('style="link"', html)
        self.assertEqual(phase, "menu")

    def test_rich_send_edit(self):
        task = bot.Task(123, "test")
        with patch.object(bot, "api", return_value={"message_id":7}) as api:
            bot.render(task, force=True)
            self.assertEqual(task.message_id, 7)
            self.assertEqual(api.call_args.args[0], "sendRichMessage")
            bot.phase(task, "probing")
            bot.render(task, force=True)
            self.assertEqual(api.call_args.args[0], "editMessageText")
            self.assertEqual(api.call_args.kwargs["message_id"], 7)

    def test_fallback(self):
        task = bot.Task(123, "test")
        with patch.object(bot, "api", side_effect=[bot.ApiError("sendRichMessage:404"), {"message_id":8}]) as api:
            bot.render(task, force=True)
            self.assertFalse(task.rich)
            self.assertEqual(api.call_args.args[0], "sendMessage")
            self.assertEqual(task.message_id, 8)

    def test_callback_auth_cancel(self):
        task = bot.Task(123, "test")
        task.message_id = 7
        bot.TASKS[123] = task
        query = {"id":"q", "from":{"id":123}, "message":{"chat":{"type":"private","id":123},"message_id":8}, "data":f"q:{task.code}:cancel"}
        with patch.object(bot, "api", return_value=True):
            bot.handle_callback(query)
            self.assertFalse(task.cancel.is_set())
            query["message"]["message_id"] = 7
            bot.handle_callback(query)
            self.assertTrue(task.cancel.is_set())
            self.assertEqual(task.phase, "cancelled")

    def test_select_and_cancel(self):
        task = bot.Task(123, "test")
        task.message_id = 7
        task.options = {"720":(720,1000)}
        bot.phase(task, "menu")
        bot.TASKS[123] = task
        query = {"id":"q", "from":{"id":123}, "message":{"chat":{"type":"private","id":123},"message_id":7}, "data":f"q:{task.code}:1080"}
        with patch.object(bot, "api", return_value=True):
            bot.handle_callback(query)
            self.assertTrue(bot.JOBS.empty())
            query["data"] = f"q:{task.code}:720"
            bot.handle_callback(query)
            self.assertEqual(task.phase, "queued_download")
            self.assertEqual(task.height, 720)
            bot.handle_callback(query)
            self.assertEqual(bot.JOBS.qsize(), 1)
            query["data"] = f"q:{task.code}:cancel"
            bot.handle_callback(query)
            self.assertEqual(task.phase, "cancelled")

    def test_progress(self):
        task = bot.Task(123, "test")
        bot.phase(task, "downloading")
        bot.progress_line(task, "MDPROG:1048576|2097152|1048576|1")
        self.assertIn("50%", task.progress)
        self.assertIn("1.00 MiB/s", task.progress)
        bot.progress_line(task, "MDPOST:started")
        self.assertEqual(task.phase, "processing")
        bot.phase(task, "uploading")
        self.assertFalse(bot.stop_task(task))

    def test_process_cancel(self):
        task = bot.Task(123, "test")
        bot.phase(task, "downloading")
        # CI uses a 256 MiB tmpfs; this test exercises cancellation, not storage reserve.
        with tempfile.TemporaryDirectory() as d, patch.object(bot, "ACTIVE_RESERVE", 0):
            work = Path(d)
            timer = threading.Timer(0.5, lambda: bot.stop_task(task))
            timer.start()
            try:
                start = time.monotonic()
                with self.assertRaises(bot.Cancelled):
                    bot.run_process(task, [sys.executable,"-c","import time; time.sleep(30)"], work, 20, work/"out")
                self.assertLess(time.monotonic()-start, 8)
            finally:
                timer.cancel()
                timer.join()

    def test_cleanup_scope_and_retention(self):
        with tempfile.TemporaryDirectory() as d, patch.object(bot, "SPOOL", Path(d)):
            root = Path(d)
            old = root / "job-12345678"
            fresh = root / "job-87654321"
            other = root / "access.sqlite3"
            old.mkdir()
            fresh.mkdir()
            other.write_text("protected")
            stamp = time.time() - bot.RETAIN_SECONDS - 60
            os.utime(old, (stamp, stamp))
            marker = fresh / ".upload-pending"
            marker.touch()
            os.utime(fresh, (stamp, stamp))
            bot.sweep_orphans()
            self.assertFalse(old.exists())
            self.assertTrue(fresh.exists())
            self.assertTrue(other.exists())
            with self.assertRaises(RuntimeError):
                bot.remove_work(other)

if __name__ == "__main__":
    unittest.main(verbosity=2)
