# syntax=docker/dockerfile:1
FROM debian:13-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates python3 python3-venv ffmpeg quickjs util-linux libssl3t64 zlib1g libstdc++6 libatomic1 \
    && rm -rf /var/lib/apt/lists/* \
    && command -v qjs
RUN groupadd -g 10001 downloader && useradd -u 10001 -g 10001 --system \
    --home-dir /var/lib/media-downloader --shell /usr/sbin/nologin downloader \
    && install -d -m 0755 /opt/media-downloader /opt/media-downloader/bin \
    && install -d -o 10001 -g 10001 -m 0700 /var/lib/media-downloader /var/lib/media-downloader/jobs /var/lib/telegram-bot-api /var/lib/telegram-bot-api/tmp
COPY requirements.txt /opt/media-downloader/requirements.txt
RUN python3 -m venv /opt/media-downloader/venv \
    && /opt/media-downloader/venv/bin/python -m pip install --no-cache-dir -r /opt/media-downloader/requirements.txt \
    && /opt/media-downloader/venv/bin/python -m pip check
COPY app/bot.py /opt/media-downloader/bot.py
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
CMD ["/opt/media-downloader/venv/bin/python", "/opt/media-downloader/bot.py"]

FROM debian:13-slim AS api-build
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git cmake ninja-build g++ gperf libssl-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 builder
WORKDIR /home/builder/src
COPY --chown=10001:10001 scripts/build-telegram-api.sh scripts/build-telegram-api.sh
COPY --chown=10001:10001 deploy/telegram-api-revision.txt deploy/telegram-api-revision.txt
USER 10001:10001
RUN bash scripts/build-telegram-api.sh /home/builder/output

FROM runtime AS full
USER root
COPY --from=api-build /home/builder/output/telegram-bot-api /opt/media-downloader/bin/telegram-bot-api
COPY --from=api-build /home/builder/output/upstream-commit.txt /opt/media-downloader/upstream-commit.txt
COPY --from=api-build /home/builder/output/LICENSE-telegram-bot-api.txt /opt/media-downloader/LICENSE-telegram-bot-api.txt
COPY --from=api-build /home/builder/output/LICENSE-tdlib.txt /opt/media-downloader/LICENSE-tdlib.txt
RUN ldd /opt/media-downloader/bin/telegram-bot-api > /opt/media-downloader/runtime-libraries.txt \
    && ! grep -q 'not found' /opt/media-downloader/runtime-libraries.txt
USER 10001:10001
