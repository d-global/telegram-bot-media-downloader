# Third-party software

This repository is intended to distribute project source, installation recipes and tests, not prebuilt binaries or container images. The project license applies only to original project files, not third-party dependencies. Installed packages retain their own licenses and notices.

| Component | License information and upstream source |
|---|---|
| yt-dlp Python package | Unlicense; https://github.com/yt-dlp/yt-dlp |
| yt-dlp-ejs | Unlicense source; wheels also include ISC-licensed meriyah and MIT-licensed astring; https://github.com/yt-dlp/ejs |
| Telegram Bot API / TDLib | Boost Software License 1.0; https://github.com/tdlib/telegram-bot-api and https://github.com/tdlib/td |
| FFmpeg / ffprobe | LGPL/GPL depending on build and linked components; https://ffmpeg.org/legal.html |
| QuickJS | See package copyright and https://bellard.org/quickjs/ |
| Python | Python Software Foundation license and incorporated third-party licenses; https://docs.python.org/3/license.html |
| Remaining Python dependencies | See the pinned requirements.txt and each wheel's installed license metadata and notices. |
| Debian packages and base image | Individual package licenses; see /usr/share/doc/*/copyright and Debian source packages. |

The upstream source revision for the local Bot API is recorded in deploy/telegram-api-revision.txt. The build obtains recursive submodules; their notices also apply.

Do not upload a compiled Bot API archive or prebuilt Docker image as part of the initial source release. Before distributing binaries or images, complete the corresponding-source, license/notice and redistribution review for the actual artifacts and all transitive components. This overview is not a complete binary distribution license inventory.

No affiliation with Telegram, YouTube or other supported platforms is implied. Their names describe compatibility. Custom emoji packs are not bundled; use assets you have permission to use.
