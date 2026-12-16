"""Настройки production. Все секреты — только из переменных окружения."""

from .base import *  # noqa: F401,F403
from .base import env, env_bool, env_int, env_list

DEBUG = False

SECRET_KEY = env("DJANGO_SECRET_KEY", required=True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "reduction.uz,www.reduction.uz")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "https://reduction.uz,https://www.reduction.uz")
WAGTAILADMIN_BASE_URL = env("WAGTAILADMIN_BASE_URL", "https://reduction.uz")

# Приложение работает за Nginx, который завершает TLS.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = False
TRUSTED_PROXY_COUNT = env_int("TRUSTED_PROXY_COUNT", 1)

SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
SECURE_HSTS_SECONDS = env_int("DJANGO_HSTS_SECONDS", 60 * 60 * 24 * 365)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = env_bool("DJANGO_HSTS_PRELOAD", False)

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
LANGUAGE_COOKIE_SECURE = True
SESSION_COOKIE_NAME = "__Host-sessionid"
CSRF_COOKIE_NAME = "__Host-csrftoken"

# Двухфакторная аутентификация обязательна для всех сотрудников с доступом к CMS.
WAGTAIL_2FA_REQUIRED = env_bool("WAGTAIL_2FA_REQUIRED", True)

if env("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Осознанные отступления от `check --deploy` (см. SECURITY.md):
#  W019 — SAMEORIGIN вместо DENY: предпросмотр страниц в CMS открывается во фрейме того же сайта;
#  W005/W021 — includeSubDomains/preload включаются переменными окружения после проверки поддоменов.
SILENCED_SYSTEM_CHECKS = ["security.W019", "security.W005", "security.W021"]

ADMINS = [("Admin", addr) for addr in env_list("DJANGO_ADMINS_EMAILS")]
