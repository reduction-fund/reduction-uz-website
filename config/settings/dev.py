"""Настройки для локальной разработки. Не использовать в production."""

import base64

from .base import *  # noqa: F401,F403
from .base import BASE_DIR, env, env_int, env_list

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

# Ключ шифрования обращений для локальной разработки (не секрет: строится из открытой фразы).
# Для production задаётся отдельный случайный ключ в .env — см. docs/TELEGRAM_BOT.md
ANTIKOR_ENCRYPTION_KEY = (
    env("ANTIKOR_ENCRYPTION_KEY") or base64.urlsafe_b64encode(b"dev-only-antikor-key-not-secret!").decode()
)

# При разработке изменения шаблонов должны быть видны сразу.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
PAGE_CACHE_SECONDS = env_int("PAGE_CACHE_SECONDS", 0)
