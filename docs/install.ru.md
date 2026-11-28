# Установка — Debian 13 / Docker Compose

Предварительная версия: базовая выдача файлов в Docker Compose подтверждена с заранее собранным Bot API совпадающей ревизии. Установка через systemd ещё не проверена вживую. Нужен отдельный Linux-сервер или виртуальная машина amd64, новый бот и минимум 12 ГиБ свободного места для работы. Компиляция Telegram Bot API требует дополнительных ресурсов. Не используйте токен уже работающего бота. Полная сетевая изоляция от локальной сети ещё не проверена.

Получите имя и токен нового бота в @BotFather, а api_id и api_hash на https://my.telegram.org. Не передавайте ключи в аргументах команд или Git. Скачивайте только материалы, на которые у вас есть разрешение.

## Debian 13

Из каталога проекта на чистом сервере:

```bash
sudo apt-get update
sudo apt-get install -y --no-install-recommends ca-certificates git cmake ninja-build g++ gperf libssl-dev zlib1g-dev
bash scripts/build-telegram-api.sh "$PWD/build/telegram-api"
sudo bash scripts/install-debian.sh "$PWD/build/telegram-api"
sudoedit /etc/media-downloader/bot.env
sudoedit /etc/media-downloader/telegram-api.env
sudo python3 scripts/enroll-owner.py
```

Сборка выполняется без root, установщик не запускает службы и не перезаписывает существующую установку. Заполните BOT_TOKEN, BOT_USERNAME, TELEGRAM_API_ID и TELEGRAM_API_HASH. Отправьте одноразовую команду из терминала своему новому боту в личном чате.

После успешной регистрации владельца один раз переключите новый бот с облачного API на локальный:

```bash
sudo python3 scripts/enroll-owner.py --logout-cloud
sudo systemctl enable --now telegram-bot-api.service
sudo systemctl enable --now media-downloader.service
sudo systemctl is-active telegram-bot-api media-downloader
```

Не повторяйте logout на рабочем локальном боте.

## Docker Compose v2

На отдельном сервере с установленным Docker и Compose:

```bash
sudo bash scripts/init-config.sh
sudoedit config/bot.env
sudoedit config/telegram-api.env
sudo python3 scripts/enroll-owner.py --config-dir "$PWD/config"
sudo docker compose build
```

Только после успешной сборки и регистрации нового бота:

```bash
sudo python3 scripts/enroll-owner.py --config-dir "$PWD/config" --logout-cloud
sudo docker compose up -d --no-build
sudo docker compose ps
```

Два сервиса, общая папка временных файлов и раздельные тома состояния. Контейнеры работают без root. Порты наружу не публикуются. Не выполняйте docker compose down -v: удалятся данные. Не публикуйте вывод docker inspect или полного docker compose config с ключами. Ограничения доступа к локальной сети настраиваются отдельно.

## Сети с FakeIP (например, Podkop)

Бот принимает IPv4 FakeIP DNS-ответы из 198.18.0.0/15 без дополнительных настроек приложения. Менять существующий DNS или VPN не требуется. Если сетевой фильтр блокирует этот диапазон, разрешайте его только через доверенный маршрутизатор FakeIP с ограничением конечных назначений. Доступ к локальным и управляющим сетям должен оставаться заблокированным. Подробнее в [SECURITY.md](../SECURITY.md).

## Проверка

Проверьте /start, /language, /sites, /status, загрузку MP4 и MP3, приглашения и очистку временных файлов. После этого проверьте перезапуск, резервные копии и оба языка. Автообновления не включены.

[Подробная инструкция на английском](install.md) · [Настройка языков](languages.md)
