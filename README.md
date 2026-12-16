# reduction.uz — официальный сайт фонда

Информационный сайт (новости, документы, сведения о фонде, контакты)
**Kambagʻallikni qisqartirish davlat maqsadli jamgʻarmasi** на четырёх языках:
oʻzbekcha (lotin), ўзбекча (кирилл), русский, English.

> Наименование фонда и все контактные данные на сайте нужно подтвердить
> у фонда: см. [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md).

Сайт только информационный: в нём нет личного кабинета, проверки задолженности,
оплаты, авторизации граждан (MyID) и форм обратной связи. Обращения принимаются
по контактам, опубликованным на сайте.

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
python manage.py bootstrap_site   # языки, главная, разделы «Новости», «Документы», «Контакты»
python manage.py setup_roles      # группы: авторы, переводчики, редакторы, администраторы
python manage.py createsuperuser
python manage.py runserver
```

Сайт: http://127.0.0.1:8000/ · CMS: http://127.0.0.1:8000/admin/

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
| [docs/EDITOR_GUIDE.md](docs/EDITOR_GUIDE.md) | Инструкция для редакторов и переводчиков |
| [SECURITY.md](SECURITY.md) | Меры безопасности и порядок сообщения об уязвимостях |
| [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md) | Что нужно подтвердить у фонда |
| [CHANGELOG.md](CHANGELOG.md) | История изменений |

## Важно

- Секреты (`.env`, ключи, пароли) в репозиторий не добавляются; шаблон — `.env.example`.
- Репозиторий публичный. Архив старого сайта в него **не** добавлен: в нём были
  тестовые персональные данные и код, который не должен быть общедоступным.
