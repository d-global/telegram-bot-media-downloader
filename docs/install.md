# Installation — Debian 13 / Docker Compose

**Early preview: basic Docker Compose live delivery verified with a revision-matched precompiled Bot API binary; systemd installation not yet live-tested.** Use a fresh dedicated Linux amd64 VM or host and a new test bot. Do not reuse credentials of any running bot. Other architectures, distributions and production upgrades are not yet supported. Network egress is not fully sandboxed; keep the VM isolated from sensitive LAN resources.

Allow at least 12 GiB free for runtime data (the downloader refuses new jobs below 8 GiB free). Building the official Telegram Bot API requires substantially more disk, RAM and time; use a separate build host if necessary. Build is pinned to the upstream commit recorded in deploy/telegram-api-revision.txt (Bot API 10.5), with its Git submodules. Python dependencies are pinned to the yt-dlp 2026.11.23 upstream pin group; OS packages and base image tags are not digest-locked. Verify the source and build provenance yourself. Do not download binaries from unknown sources.

Obtain your own bot username and token from @BotFather, and Telegram api_id/api_hash from https://my.telegram.org. Do not paste credentials into shell arguments, screenshots, Git or logs. For security, use a dedicated new bot; stop any competing poller and remove webhooks before enrollment. This project serves only permitted public media.

## Option A: Debian 13 (systemd)

From the project directory on a fresh Debian 13 amd64 machine:

```bash
sudo apt-get update
sudo apt-get install -y --no-install-recommends ca-certificates git cmake ninja-build g++ gperf libssl-dev zlib1g-dev
# Build as a normal user, not root:
bash scripts/build-telegram-api.sh "$PWD/build/telegram-api"
# Installs files and dependencies, runs offline tests, no services started:
sudo bash scripts/install-debian.sh "$PWD/build/telegram-api"
```

The installer intentionally refuses existing application paths or service account. It is not an upgrade or uninstall tool. If it stops halfway, review the error; don't blindly delete state or rerun.

Edit the root-only files using a local editor:

```bash
sudoedit /etc/media-downloader/bot.env
sudoedit /etc/media-downloader/telegram-api.env
sudo python3 scripts/enroll-owner.py
```

Fill BOT_TOKEN, BOT_USERNAME (without @), TELEGRAM_API_ID and TELEGRAM_API_HASH in the appropriate files. The enrollment script prints a one-time challenge; send it privately to your own new bot. It creates owner.env mode 0600. Before switching from the cloud Bot API, explicitly run the one-time cloud logout:

```bash
sudo python3 scripts/enroll-owner.py --logout-cloud
sudo systemctl enable --now telegram-bot-api.service
sudo systemctl enable --now media-downloader.service
sudo systemctl is-active telegram-bot-api media-downloader
```

Only run logout for the new bot and only once, after successful enrollment. Do not repeat on a working local deployment. The local API binds loopback only. No public port or reverse proxy is necessary.

## Option B: Docker Compose v2

On a dedicated Linux amd64 machine with Docker Engine and Compose v2 already installed, from the project directory:

```bash
sudo bash scripts/init-config.sh
sudoedit config/bot.env
sudoedit config/telegram-api.env
sudo python3 scripts/enroll-owner.py --config-dir "$PWD/config"
sudo docker compose build
```

Build first so you do not migrate a working token to an unbuilt server. After successful build, and only for the new enrolled bot:

```bash
sudo python3 scripts/enroll-owner.py --config-dir "$PWD/config" --logout-cloud
sudo docker compose up -d --no-build
sudo docker compose ps
```

Two containers use the same local image with separate environment files. No port is published. The API listens on the private Compose network; a TCP health check only confirms that its listener is available, not authentication. Both run as UID/GID 10001, with read-only root filesystem, dropped capabilities and separate state volumes. The jobs volume is shared at the same absolute path; the API sees it read-only. This is necessary for file:// uploads. Docker admins can access environment values and volumes; protect host access and never share rendered compose config or docker inspect output containing secrets. Do not use docker compose down -v: it deletes persistent state. Network isolation from the host/LAN still requires a separate firewall/VM policy.

## FakeIP networks

The bot accepts IPv4 FakeIP DNS answers in 198.18.0.0/15 without additional application settings. Keep your existing DNS and proxy routing. If your workload firewall blocks this range, allow it only through a trusted FakeIP router that enforces destination restrictions. Keep private and management networks blocked. See [SECURITY.md](../SECURITY.md).

## Verify

In the private bot chat, use /start, /language, /sites and /status (owner only). Try a short permitted MP4 and MP3, verify actual playback, temporary file cleanup and a test invitation. Confirm both languages, then verify restart persistence during an idle maintenance window. No automatic update of the running deployment. Back up config, database and API state securely; don't run two copies with the same token.

Sources: https://core.telegram.org/bots/api#using-a-local-bot-api-server and https://github.com/tdlib/telegram-bot-api ; EJS setup https://github.com/yt-dlp/yt-dlp/wiki/EJS .
