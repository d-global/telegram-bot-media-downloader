# Media Downloader

English | [Русский](README.ru.md)

**Early preview — basic live delivery verified.** Self-hosted Telegram bot for downloading permitted public video and audio. No public web endpoint, invitation-only access by default.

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

## Bot interface

Real screenshots from the test bot. The interface supports both English and Russian.

<table>
  <tr>
    <td width="50%" valign="top"><strong>Welcome and supported platforms</strong><br><a href="docs/screenshots/01-start-and-sites.png"><img src="docs/screenshots/01-start-and-sites.png" width="320" alt="Welcome and supported platforms"></a></td>
    <td width="50%" valign="top"><strong>Quality selection and size estimates</strong><br><a href="docs/screenshots/02-quality-selection.png"><img src="docs/screenshots/02-quality-selection.png" width="320" alt="Quality selection and size estimates"></a></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>Starting a download</strong><br><a href="docs/screenshots/03-download-start.png"><img src="docs/screenshots/03-download-start.png" width="320" alt="Starting a download"></a></td>
    <td width="50%" valign="top"><strong>Progress, speed and ETA</strong><br><a href="docs/screenshots/04-download-progress.png"><img src="docs/screenshots/04-download-progress.png" width="320" alt="Progress, speed and ETA"></a></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>File processing</strong><br><a href="docs/screenshots/05-processing.png"><img src="docs/screenshots/05-processing.png" width="320" alt="File processing"></a></td>
    <td width="50%" valign="top"><strong>Video delivery (279.6 MiB)</strong><br><a href="docs/screenshots/06-video-delivery.png"><img src="docs/screenshots/06-video-delivery.png" width="320" alt="Video delivery (279.6 MiB)"></a></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>MP3 delivery (13.3 MiB)</strong><br><a href="docs/screenshots/07-audio-delivery.png"><img src="docs/screenshots/07-audio-delivery.png" width="320" alt="MP3 delivery (13.3 MiB)"></a></td>
    <td width="50%" valign="top"><strong>Language selection</strong><br><a href="docs/screenshots/08-language-selection.png"><img src="docs/screenshots/08-language-selection.png" width="320" alt="Language selection"></a></td>
  </tr>
</table>

Third-party video previews are shown to demonstrate the interface; they are not covered by the project license.

## Status and limitations

The earlier implementation confirmed YouTube MP4 and VK MP3 delivery. Offline URL routing covers 14 platforms; real availability is not guaranteed. Automated tests, Compose validation and the full local Bot API image build have passed. A fresh Docker Compose deployment using a previously compiled, revision-matched Bot API binary delivered YouTube MP4 (up to 279.6 MiB in live tests) and MP3, with English/Russian language switching. Temporary job cleanup was verified. FakeIP DNS in 198.18.0.0/15 is supported without extra bot settings; see [network requirements](SECURITY.md). Playback, fresh systemd installation, and broader live acceptance remain unverified. Private media, playlists, live streams and bypassing authentication are not supported. Download only material you are authorized to download.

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
