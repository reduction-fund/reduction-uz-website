#!/bin/sh
# Ожидание базы данных и (по желанию) применение миграций перед запуском.
set -eu

python - <<'PY'
import os, sys, time
import psycopg

params = dict(
    host=os.environ.get("POSTGRES_HOST", "db"),
    port=os.environ.get("POSTGRES_PORT", "5432"),
    dbname=os.environ.get("POSTGRES_DB", "reduction"),
    user=os.environ.get("POSTGRES_USER", "reduction"),
    password=os.environ.get("POSTGRES_PASSWORD", ""),
    connect_timeout=3,
)
for attempt in range(60):
    try:
        psycopg.connect(**params).close()
        break
    except psycopg.OperationalError:
        time.sleep(2)
else:
    sys.exit("PostgreSQL недоступен")
PY

if [ "${DJANGO_MIGRATE:-0}" = "1" ]; then
    python manage.py migrate --noinput
    # Разовый перенос постоянных разделов с gov.uz/mj: заполняет только пустые страницы
    # и поля, повторно не выполняется. Ошибка переноса не мешает запуску сайта.
    if [ "${DJANGO_IMPORT_GOVUZ:-1}" = "1" ]; then
        python manage.py import_govuz --once || echo "Перенос с gov.uz не выполнен — см. журнал выше" >&2
    fi
    # База ответов помощника: загружается один раз для каждой версии файлов assistant/seed,
    # правки сотрудников сохраняются. Без неё сайт работает как обычно.
    python manage.py load_assistant --once || echo "База помощника не загружена — см. журнал выше" >&2
    # Файлы, которые уже стоят на сайте, — в реестр опубликованных (core/published_files.py).
    python manage.py check_published_files --register-only \
        || echo "Реестр опубликованных файлов не дополнен — см. журнал выше" >&2
    # Новая версия шаблонов и стилей: сохранённые копии страниц больше не годятся.
    python manage.py clear_page_cache || echo "Кэш страниц не сброшен — устареет сам по таймауту" >&2
fi

exec "$@"
