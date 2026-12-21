"""Настройки для автоматических тестов (pytest)."""

import base64

from .base import *  # noqa: F401,F403
from .base import BASE_DIR, env

DEBUG = False
SECRET_KEY = "test-only-key"  # noqa: S105  # nosec B105 — только для тестов
ALLOWED_HOSTS = ["testserver", "localhost"]

# В CI тесты идут на PostgreSQL (POSTGRES_HOST задан); локально допустим SQLite.
if not env("POSTGRES_HOST"):
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "test.sqlite3"}}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
WAGTAIL_2FA_REQUIRED = False
AXES_ENABLED = False

# Ключ шифрования обращений только для тестов (не секрет: строится из открытой фразы).
ANTIKOR_ENCRYPTION_KEY = base64.urlsafe_b64encode(b"test-only-antikor-key-not-secret").decode()
ANTIKOR_ENCRYPTION_OLD_KEYS = []

# Кэш в памяти процесса; кэш страниц включают отдельные тесты через override_settings.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
PAGE_CACHE_SECONDS = 0
