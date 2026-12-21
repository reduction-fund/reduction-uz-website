# Переменные окружения

В production все значения задаются в файле `.env` рядом с `docker-compose.yml`
(шаблон — `.env.example`). Файл хранится только на сервере, права `600`.

## Django

| Переменная | Обязательна | По умолчанию | Описание |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | **да** (production) | — | Секретный ключ. Без него приложение не запустится. Генерация: `python3 -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `DJANGO_ALLOWED_HOSTS` | нет | `reduction.uz,www.reduction.uz` | Допустимые имена хоста, через запятую |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | нет | `https://reduction.uz,https://www.reduction.uz` | Доверенные источники для форм CMS |
| `WAGTAILADMIN_BASE_URL` | нет | `https://reduction.uz` | Адрес сайта в письмах и ссылках CMS |
| `DJANGO_ADMIN_PATH` | рекомендуется | `admin` | Адрес админки: `https://reduction.uz/<значение>/`. Задайте случайный (`openssl rand -hex 12`), чтобы вход в CMS нельзя было найти перебором. Только латиница, цифры, `-`, `_`. Пока стоит `admin`, `check --deploy` выдаёт предупреждение `core.W001`. После смены перезапустите `web` и `bot` |
| `DJANGO_ADMINS_EMAILS` | нет | — | Адреса для писем об ошибках сервера (через запятую) |
| `DJANGO_SECURE_SSL_REDIRECT` | нет | `true` | Перенаправление HTTP → HTTPS на уровне Django |
| `DJANGO_HSTS_SECONDS` | нет | `31536000` | Срок HSTS |
| `DJANGO_HSTS_INCLUDE_SUBDOMAINS` | нет | `false` | Включать после проверки, что все поддомены работают по HTTPS |
| `DJANGO_HSTS_PRELOAD` | нет | `false` | Только вместе с предыдущим и после подачи домена в hstspreload.org |
| `WAGTAIL_2FA_REQUIRED` | нет | `true` в production | Обязательная двухфакторная аутентификация в CMS |
| `TRUSTED_PROXY_COUNT` | нет | `1` в production | Сколько обратных прокси перед приложением (для определения IP клиента). Если перед Nginx появится CDN/балансировщик — увеличить |
| `AXES_FAILURE_LIMIT` | нет | `5` | Неудачных входов до блокировки |
| `AXES_COOLOFF_HOURS` | нет | `1` | Длительность блокировки, часов |
| `LOG_LEVEL` | нет | `INFO` | Уровень журналирования |
| `STATIC_ROOT`, `MEDIA_ROOT` | нет | задаются в образе | Каталоги статики и загруженных файлов |

## PostgreSQL

Эти же переменные читает контейнер `db` при первом запуске.

| Переменная | Обязательна | По умолчанию | Описание |
|---|---|---|---|
| `POSTGRES_DB` | нет | `reduction` | Имя базы |
| `POSTGRES_USER` | нет | `reduction` | Пользователь |
| `POSTGRES_PASSWORD` | **да** | — | Пароль. Генерация: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `POSTGRES_HOST` | нет | `db` в compose | Адрес сервера БД. В разработке без этой переменной используется SQLite |
| `POSTGRES_PORT` | нет | `5432` | |
| `POSTGRES_CONN_MAX_AGE` | нет | `60` | Время жизни соединения, секунд |

## Почта (необязательно)

Без `EMAIL_HOST` письма не отправляются, а сброс пароля в CMS отключён
(пароль сбрасывает администратор).

| Переменная | По умолчанию |
|---|---|
| `EMAIL_HOST` | — |
| `EMAIL_PORT` | `587` |
| `EMAIL_HOST_USER` | — |
| `EMAIL_HOST_PASSWORD` | — |
| `EMAIL_USE_TLS` | `true` |
| `DEFAULT_FROM_EMAIL` | `noreply@reduction.uz` |

## Telegram-бот «Антикоррупция» (необязательно)

Основное место для токена и Telegram ID сотрудника — админка
(**Настройки → Telegram-бот (антикоррупция)**, только суперпользователь). Переменные ниже
нужны, если токен решено держать только на сервере. Если переменная задана,
она важнее значения из админки (в админке об этом будет предупреждение).
Подробно — [TELEGRAM_BOT.md](TELEGRAM_BOT.md).

| Переменная | По умолчанию | Описание |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | — | Токен от @BotFather |
| `TELEGRAM_GROUP_ID` | — | ID закрытой супергруппы с темами, куда поступают обращения (`-100…`; узнать — командой `/id` в группе) |
| `TELEGRAM_REVIEWER_IDS` | — | Telegram ID ответственных через запятую: только они отвечают заявителям и меняют статусы (узнать — `/id` в личном чате с ботом) |
| `TELEGRAM_OPERATOR_CHAT_ID` | — | Устарело (до перехода на группу): если задано, этот ID тоже считается ответственным |
| `TELEGRAM_API_BASE` | `https://api.telegram.org` | Адрес Bot API. Менять только для собственного сервера Bot API или тестов |

## Шифрование персональных данных обращений (обязательно)

| Переменная | По умолчанию | Описание |
|---|---|---|
| `ANTIKOR_ENCRYPTION_KEY` | — | **Обязательна.** Ключ Fernet (44 символа) для шифрования Ф. И. О., телефонов и текстов обращений. Без него сайт и бот не запускаются (`antikor.E001`). Сгенерировать: `python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`. Храните копию ключа отдельно от резервных копий базы: без ключа данные не восстановить |
| `ANTIKOR_ENCRYPTION_OLD_KEYS` | — | Прежние ключи через запятую — только на время смены ключа (см. [TELEGRAM_BOT.md](TELEGRAM_BOT.md), раздел 6) |

## Видеоблог (необязательно)

| Переменная | По умолчанию | Описание |
|---|---|---|
| `VIDEO_MAX_UPLOAD_MB` | `500` | Предел размера загружаемого видео, МБ. Nginx пропускает загрузку видео до 520 МБ (`client_max_body_size` в `location ^~ /admin/snippets/blog/video/`): если поднимаете предел, поднимите и его |
| `FILE_UPLOAD_TEMP_DIR` | `<MEDIA_ROOT>/.upload-tmp` | Куда пишутся загружаемые файлы до сохранения. По умолчанию — на томе `media`, а не в `/tmp` (в контейнере `/tmp` находится в оперативной памяти) |

## Кэш страниц (необязательно)

| Переменная | По умолчанию | Описание |
|---|---|---|
| `PAGE_CACHE_SECONDS` | `300` | Сколько секунд хранится готовая страница для посетителей без входа. Публикация сбрасывает кэш сразу; срок ограничивает только то, что меняется само со временем (статус тендера по сроку). `0` — кэш выключен |
| `CACHE_MAX_ENTRIES` | `3000` | Сколько записей держит общий кэш (таблица `django_cache`) |

## Gunicorn (необязательно)

| Переменная | По умолчанию |
|---|---|
| `GUNICORN_WORKERS` | `2 × CPU + 1`, не более 5 |
| `GUNICORN_THREADS` | `2` |
| `GUNICORN_TIMEOUT` | `30` |
| `GUNICORN_LOGLEVEL` | `info` |

## Служебные

| Переменная | Где | Описание |
|---|---|---|
| `DJANGO_MIGRATE` | compose, сервис `web` | `1` — применять миграции при запуске |
| `DJANGO_IMPORT_GOVUZ` | compose, сервис `web` (по умолчанию `1`) | `0` — не выполнять разовый перенос разделов с gov.uz после миграций |
| `DJANGO_SETTINGS_MODULE` | образ | `config.settings.production` |

## Скрипты обслуживания (переменные оболочки, не `.env`)

| Переменная | Скрипт | Описание |
|---|---|---|
| `LETSENCRYPT_EMAIL` | `init-letsencrypt.sh` | Адрес для уведомлений Let's Encrypt |
| `DOMAINS`, `STAGING`, `DUMMY_ONLY` | `init-letsencrypt.sh` | Домены, тестовый режим, только временный сертификат |
| `BACKUP_DIR`, `BACKUP_KEEP_DAYS` | `backup.sh` | Каталог и срок хранения копий |
| `BACKUP_AGE_RECIPIENT` | `backup.sh` | Открытый ключ age для шифрования копий |
| `BACKUP_RCLONE_REMOTE` | `backup.sh` | Внешнее хранилище rclone для копий |
| `BACKUP_AGE_IDENTITY` | `restore.sh` | Файл закрытого ключа age для расшифровки |
| `RESTORE_CONFIRM` | `restore.sh` | Имя базы — подтверждение без интерактивного ввода |
