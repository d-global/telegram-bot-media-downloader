# Language / Язык

The bot supports English and Russian. On each new request it uses the Telegram language code (ru and ru-* select Russian; all other or missing codes select English) unless the authorized user has saved a preference. Use /language and the buttons, or /language en, /language ru, /language auto. The override is stored in SQLite and survives a restart. New tasks use the current language; an existing task keeps the language it started with. Revoking a user also removes their preference. No translation service is contacted.

Бот поддерживает русский и английский языки. Язык берётся из настроек Telegram, если пользователь не сохранил свой выбор. Команда /language открывает меню, /language ru, /language en и /language auto переключают язык напрямую. Выбор сохраняется после перезапуска. Уже начатое задание остаётся на прежнем языке, новые задания используют новый язык. При отзыве доступа языковая настройка удаляется. Внешние сервисы перевода не используются.

## Telegram command descriptions

Set command descriptions separately in the default language (English) and Russian via BotFather or the Bot API setMyCommands with language_code. These are configuration examples, not runtime registration. Bot command-menu localization follows Telegram client settings, not the bot's /language preference. Owner-only commands still require server-side authorization; scope them to the owner's private chat if desired.

English:

```text
start - Start and help
sites - Supported platforms
mp3 - Download audio
language - Choose language
invite - Invite a user
users - List users
revoke - Revoke access
status - Service status
siteicons - Configure platform icons
```

Русский:

```text
start - Главное меню и помощь
sites - Поддерживаемые платформы
mp3 - Скачать аудио
language - Выбрать язык
invite - Пригласить пользователя
users - Список пользователей
revoke - Отозвать доступ
status - Состояние сервиса
siteicons - Настроить иконки платформ
```

The /mp3 command takes a link as its argument. /invite, /users, /revoke, /status and /siteicons are owner-only. /language does not grant access to users without an invitation.
