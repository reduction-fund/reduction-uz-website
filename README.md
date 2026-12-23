# reduction.uz — официальный сайт фонда

Информационный сайт (новости, документы, сведения о фонде, контакты)
и антикоррупционный Telegram-бот
**Özbekiston Respublikasi Kambağallikni qisqartiriş davlat maqsadli jamğarmasi**
(Государственный целевой фонд сокращения бедности Республики Узбекистан) на четырёх языках:
özbekça (lotin), ўзбекча (кирилл), русский, English.

> Наименование фонда и все контактные данные на сайте нужно подтвердить
> у фонда: см. [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md).

Сайт только информационный: в нём нет личного кабинета, проверки задолженности,
оплаты, авторизации граждан (MyID) и форм обратной связи. Обращения принимаются
по контактам, опубликованным на сайте, а сообщения о коррупции — через
Telegram-бот: обращения приходят ответственному сотруднику, он отвечает прямо
в Telegram, переписка сохраняется в админке ([docs/TELEGRAM_BOT.md](docs/TELEGRAM_BOT.md)).

Структура сайта — 7 разделов главного меню и 37 подразделов на каждом языке
(«О фонде», «Деятельность», «Государственные услуги», «Документы»,
«Цифровое правительство», «Пресс-центр», «Контакты»); разделы и подразделы
создаются, переименовываются, переносятся и удаляются в CMS. Светлая и тёмная темы.

## Технологии

| Компонент | Версия | Поддержка |
|---|---|---|
| Python | 3.13 | до 10.2029 |
| Django | 5.2 LTS | до 04.2028 |
| Wagtail (CMS) | 7.4 LTS | выпуск 05.2026, расширенная поддержка |
| PostgreSQL | 18 | до 11.2030 |
| Nginx | 1.30 | стабильная ветка |
| Gunicorn | 27 | |

Развёртывание: Docker Compose на одном VPS, TLS от Let's Encrypt.
Подробности: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Быстрый старт (разработка)

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements/lock.txt -r requirements/dev.txt
python manage.py migrate
python manage.py bootstrap_site   # языки, главные страницы, все разделы и подразделы по карте сайта
python manage.py setup_roles      # группы: авторы, переводчики, редакторы, администраторы, антикоррупция
python manage.py createsuperuser
python manage.py runserver        # сайт
python manage.py runbot           # Telegram-бот (во втором терминале)
```

Сайт: http://127.0.0.1:8000/ · CMS: http://127.0.0.1:8000/admin/ (на сервере — адрес из `DJANGO_ADMIN_PATH`) ·
токен бота: CMS → «Настройки» → «Telegram-бот (антикоррупция)».
В VS Code сайт и бот запускаются вместе: «Запуск и отладка» → «Сайт + бот».

Без переменной `POSTGRES_HOST` для разработки используется SQLite; production
и CI работают на PostgreSQL. Подробнее: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Проверки

```bash
pytest
ruff check . && ruff format --check .
bandit -c pyproject.toml -r . -q
pip-audit -r requirements/lock.txt
```

Всё это, а также сборка Docker-образа, выполняется в GitHub Actions
(`.github/workflows/ci.yml`).

## Документация

| Документ | Содержание |
|---|---|
| [docs/AUDIT_REPORT.md](docs/AUDIT_REPORT.md) | Разбор старого кода: что было, что убрано и почему |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Архитектура, выбор CMS, многоязычность, структура проекта |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Локальная разработка, тесты, переводы интерфейса |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Установка на VPS, TLS, обновления, резервные копии |
| [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md) | Все переменные окружения |
| [docs/EDITOR_GUIDE.md](docs/EDITOR_GUIDE.md) | Инструкция для редакторов и переводчиков: страницы, разделы и подразделы |
| [docs/ASSISTANT.md](docs/ASSISTANT.md) | «Помощник Фонда» на сайте: правка ответов, статистика, устройство |
| [docs/TELEGRAM_BOT.md](docs/TELEGRAM_BOT.md) | Telegram-бот «Антикоррупция»: настройка, ответы заявителям, запуск в VS Code |
| [SECURITY.md](SECURITY.md) | Меры безопасности и порядок сообщения об уязвимостях |
| [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) | Что нужно подтвердить у фонда |
| [CHANGELOG.md](CHANGELOG.md) | История изменений |

## Важно

- Секреты (`.env`, ключи, пароли) в репозиторий не добавляются; шаблон — `.env.example`.
- Репозиторий публичный. Архив старого сайта в него **не** добавлен: в нём были
  тестовые персональные данные и код, который не должен быть общедоступным.
