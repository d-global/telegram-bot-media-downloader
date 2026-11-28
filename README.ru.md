# Media Downloader

[English](README.md) | Русский

**Предварительная версия. Базовая выдача файлов проверена.** Telegram-бот для самостоятельного размещения и скачивания разрешённых публичных видео и музыки. Не требует открытого веб-сервиса и работает по приглашениям владельца.

## Возможности

- 14 настроенных медиаплатформ, включая YouTube, VK, TikTok, Instagram и SoundCloud. Доступность зависит от площадки и версии yt-dlp.
- MP4 до 1080p при наличии формата, MP3, предварительная оценка размера, цветные кнопки, прогресс и отмена.
- Лимит файла 1,9 ГБ через локальный Telegram Bot API, длительность до 30 минут.
- Русский и английский: автоматическое определение или /language, индивидуальные настройки.
- Одноразовые приглашения, отзыв доступа, ограниченная очередь, очистка временных файлов.
- Установщики для Debian 13 amd64 и Docker Compose v2.

## Быстрый старт

Выберите [инструкцию установки](docs/install.ru.md). Нужен отдельный Linux-сервер или VM, новый токен BotFather и собственные Telegram API ID/hash. Перед запуском настройте сетевую изоляцию согласно [SECURITY.md](SECURITY.md). Не подключайте существующий работающий токен.

Отправьте /start в личном чате с ботом, выберите язык через /language, используйте /sites для списка платформ. Отправьте ссылку на отдельное видео или трек, выберите формат. Команда /mp3 принимает ссылку.

## Интерфейс бота

Реальные скриншоты тестового бота. Интерфейс доступен на русском и английском.

<table>
  <tr>
    <td width="50%" valign="top"><strong>Приветствие и список платформ</strong><br><a href="docs/screenshots/01-start-and-sites.png"><img src="docs/screenshots/01-start-and-sites.png" width="320" alt="Приветствие и список платформ"></a></td>
    <td width="50%" valign="top"><strong>Выбор качества и оценка размера</strong><br><a href="docs/screenshots/02-quality-selection.png"><img src="docs/screenshots/02-quality-selection.png" width="320" alt="Выбор качества и оценка размера"></a></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>Начало скачивания</strong><br><a href="docs/screenshots/03-download-start.png"><img src="docs/screenshots/03-download-start.png" width="320" alt="Начало скачивания"></a></td>
    <td width="50%" valign="top"><strong>Прогресс, скорость и оставшееся время</strong><br><a href="docs/screenshots/04-download-progress.png"><img src="docs/screenshots/04-download-progress.png" width="320" alt="Прогресс, скорость и оставшееся время"></a></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>Обработка файла</strong><br><a href="docs/screenshots/05-processing.png"><img src="docs/screenshots/05-processing.png" width="320" alt="Обработка файла"></a></td>
    <td width="50%" valign="top"><strong>Выдача видео (279,6 МиБ)</strong><br><a href="docs/screenshots/06-video-delivery.png"><img src="docs/screenshots/06-video-delivery.png" width="320" alt="Выдача видео (279,6 МиБ)"></a></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>Выдача MP3 (13,3 МиБ)</strong><br><a href="docs/screenshots/07-audio-delivery.png"><img src="docs/screenshots/07-audio-delivery.png" width="320" alt="Выдача MP3 (13,3 МиБ)"></a></td>
    <td width="50%" valign="top"><strong>Переключение языка</strong><br><a href="docs/screenshots/08-language-selection.png"><img src="docs/screenshots/08-language-selection.png" width="320" alt="Переключение языка"></a></td>
  </tr>
</table>

Изображения предпросмотра сторонних видео показаны только для демонстрации интерфейса; лицензия проекта на них не распространяется.

## Статус и ограничения

Предыдущая реализация подтвердила выдачу YouTube MP4 и VK MP3. Маршрутизация 14 платформ проверяется офлайн; это не гарантия скачивания с каждой. Автоматические тесты, проверка Compose и полная сборка образа с локальным Bot API пройдены. На чистой установке Docker Compose с ранее собранным бинарником Bot API той же ревизии подтверждена выдача YouTube MP4 (до 279,6 МиБ в реальных тестах) и MP3, а также переключение языков. Очистка временной папки проверена. FakeIP DNS в диапазоне 198.18.0.0/15 поддерживается без дополнительных настроек бота; см. [сетевые требования](SECURITY.md). Воспроизведение файлов, установка через systemd и остальные сценарии реальной приёмки пока не проверены. Не поддерживаются приватные материалы, плейлисты, прямые трансляции и скачивание в обход авторизации. Скачивайте только то, на что имеете право.

[Языки](docs/languages.md) · [Безопасность](SECURITY.md) · [Сторонние лицензии](THIRD_PARTY_NOTICES.md)

Собственный код распространяется по [лицензии MIT](LICENSE). Сторонние компоненты сохраняют свои лицензии. Проект не связан с Telegram или медиаплатформами.
