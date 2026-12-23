# Разработка

## Окружение

Нужны Python 3.13 и (для работы с переводами интерфейса) GNU gettext.
PostgreSQL для разработки необязателен: без `POSTGRES_HOST` используется SQLite.

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements/lock.txt -r requirements/dev.txt
python manage.py migrate
python manage.py bootstrap_site
python manage.py setup_roles
python manage.py createsuperuser
python manage.py runserver
python manage.py runbot       # Telegram-бот, во втором терминале (см. TELEGRAM_BOT.md)
```

Для Windows команды те же, кроме создания окружения:
`py -3.13 -m venv .venv` и `.venv\Scripts\Activate.ps1`.
В VS Code есть готовая конфигурация `.vscode/launch.json`: «Сайт + бот».

`bootstrap_site` можно запускать повторно: он создаёт только то, чего не хватает
(4 языка, главные страницы, все разделы и подразделы по карте сайта, быстрые
ссылки на главной, черновые наименования фонда в настройках сайта).
Структура описана в `STRUCTURE` в `core/management/commands/bootstrap_site.py`.
Страницы, которые уже есть, команда не меняет: правки, сделанные в CMS, сохраняются.

Чтобы работать с PostgreSQL, задайте переменные `POSTGRES_HOST`, `POSTGRES_DB`,
`POSTGRES_USER`, `POSTGRES_PASSWORD` (см. [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md)).

## Настройки

| Модуль | Когда используется |
|---|---|
| `config.settings.dev` | `manage.py` по умолчанию: DEBUG, письма в консоль, SQLite без `POSTGRES_HOST` |
| `config.settings.test` | pytest: быстрый хеш паролей, файлы в памяти, без 2FA и блокировок |
| `config.settings.production` | `wsgi.py` и Docker-образ: все проверки безопасности, секреты только из окружения |

## Тесты и проверки

```bash
pytest                                   # на SQLite
POSTGRES_HOST=localhost pytest           # на PostgreSQL (как в CI)
ruff check . && ruff format --check .
bandit -c pyproject.toml -r . -q
shellcheck deploy/scripts/*.sh docker/entrypoint.sh
pip-audit -r requirements/lock.txt
python manage.py makemigrations --check --dry-run
DJANGO_SETTINGS_MODULE=config.settings.production DJANGO_SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(64))") \
    python manage.py check --deploy --fail-level WARNING
```

Тесты покрывают: все 4 языка и переключение между ними, отсутствие подмены
языка, hreflang и sitemap, поиск по языку, структуру разделов по карте сайта,
удаление старых функций (проверка долга, кабинет, MyID), заголовки безопасности,
настройки production, роли, полноту переводов интерфейса, Telegram-бот
(весь сценарий на 4 языках, ответы сотрудника и уточнения заявителя,
длина кнопок — с поддельным Telegram API, без сети), помощник на сайте (числа
в ответах сверяются с текстом закона, 256 вопросов на 4 языках, ограничения запросов).

Структура страниц создаётся один раз на всю сессию тестов (`tests/conftest.py`),
каждый тест работает в своей транзакции, которая откатывается.

## Переводы интерфейса

Строки интерфейса пишутся в шаблонах на английском:
`{% translate "All news" %}`. После добавления строк:

```bash
python manage.py makemessages -a --no-location --no-obsolete
# переведите новые строки в locale/{uz_Latn,uz_Cyrl,ru}/LC_MESSAGES/django.po
python manage.py compilemessages --ignore=.venv
```

Файлы `.mo` коммитятся вместе с `.po` (образ собирается без gettext).
Тест `tests/test_translations.py` не даст забыть перевод или компиляцию.

Тексты страниц, новостей и документов переводятся не здесь, а в CMS
(см. [EDITOR_GUIDE.md](EDITOR_GUIDE.md)).

## Модели и миграции

После изменения моделей:

```bash
python manage.py makemigrations
python manage.py migrate
```

Новые типы страниц добавляются в соответствующее приложение; разрешённые
места в дереве задаются `parent_page_types` / `subpage_types`.
Поля, которые различаются по языкам, у страниц — обычные поля (каждый язык —
своя страница). У справочников (snippets), общих для всех языков, — набор
полей `*_uz_latn`, `*_uz_cyrl`, `*_ru`, `*_en` (см. `core.models.MultilingualNameMixin`).

## Зависимости

- `requirements/base.txt` — прямые зависимости с точными версиями;
- `requirements/lock.txt` — полный список (вместе с транзитивными), из него
  собирается образ;
- `requirements/dev.txt` — инструменты разработки.

Обновление: измените версию в `base.txt`, установите в чистое окружение
и пересоздайте `lock.txt` командой `pip freeze`. Затем прогоните тесты и `pip-audit`.

## Docker локально

```bash
cp .env.example .env    # заполните DJANGO_SECRET_KEY и POSTGRES_PASSWORD
docker compose build
docker compose up -d db web scheduler bot
docker compose exec web python manage.py bootstrap_site --hostname localhost
```

Без сертификата Nginx не запустится; для проверки всей цепочки см.
`DUMMY_ONLY=1` в [DEPLOYMENT.md](DEPLOYMENT.md).
