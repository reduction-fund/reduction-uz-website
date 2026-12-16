"""Настройки для локальной разработки. Не использовать в production."""

from .base import *  # noqa: F401,F403
from .base import BASE_DIR, env, env_list

DEBUG = True
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-do-not-use-in-production")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]")

# Без POSTGRES_HOST в окружении — SQLite для быстрого старта.
# Для проверки поиска и миграций используйте PostgreSQL (docker compose).
if not env("POSTGRES_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
WAGTAILADMIN_BASE_URL = "http://localhost:8000"
