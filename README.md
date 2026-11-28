# Media Downloader

English | [Русский](README.ru.md)

**Early preview — live acceptance pending.** Self-hosted Telegram bot for downloading permitted public video and audio. No public web endpoint, invitation-only access by default.

## Features

- 14 configured media platforms, including YouTube, VK, TikTok, Instagram and SoundCloud. Availability varies by platform and yt-dlp version.
- MP4 up to 1080p where available, MP3, estimated file size, colored buttons, progress and cancellation.
- 1.9 GB file limit through a local Telegram Bot API server; media duration up to 30 minutes.
- English and Russian, automatically detected or selected with /language; independent user preferences.
- Single-use invitations, access revocation, bounded queue and temporary-file cleanup.
- Installation recipes for Debian 13 amd64 and Docker Compose v2.

## Getting started

Follow the [installation guide](docs/install.md) on a dedicated Linux VM or server. Obtain a new BotFather token and your own Telegram API ID/hash. Set up network isolation according to [SECURITY.md](SECURITY.md) before use. Do not reuse a running bot's token.

Open a private chat with your bot and send /start, choose a language using /language, and see configured platforms with /sites. Send a single video or track link and choose a format. /mp3 accepts a link argument.

## Status and limitations

The earlier implementation confirmed YouTube MP4 and VK MP3 delivery. Offline URL routing covers 14 platforms; real availability is not guaranteed. Automated tests, Compose validation and the full local Bot API image build have passed. A clean live installation and end-to-end Telegram delivery in this edition have not yet been verified. Private media, playlists, live streams and bypassing authentication are not supported. Download only material you are authorized to download.

[Language settings](docs/languages.md) · [Security](SECURITY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Original project code is licensed under the [MIT License](LICENSE). Dependencies retain their own licenses. This project is not affiliated with Telegram or any media platform.

## Development

Linux CPython 3.13:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tests/test_bot.py app/bot.py
```

The tests use synthetic credentials, no production database and mocked network access. Do not include real credentials, databases, logs or downloaded media in contributions.
