"""Базовые настройки проекта reduction.uz.

Общие для всех окружений. Значения, зависящие от окружения, читаются из
переменных окружения (см. docs/ENVIRONMENT_VARIABLES.md). Секреты в коде
не хранятся.
"""

import os
import re
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env(name: str, default: str | None = None, *, required: bool = False) -> str | None:
    value = os.environ.get(name)
    if value is None or value == "":
        if required:
            raise ImproperlyConfigured(f"Не задана переменная окружения {name}")
        return default
    return value


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    return int(value) if value not in (None, "") else default


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name, default) or ""
    return [item.strip() for item in raw.split(",") if item.strip()]


# --------------------------------------------------------------------------
# Приложения
# --------------------------------------------------------------------------

INSTALLED_APPS = [
    # Проект
    "core",
    "home",
    "pages",
    "news",
    "documents",
    "tenders",
    "antikor",
    "assistant",
    "blog",
    "search",
    # Wagtail
    "wagtail.contrib.settings",
    "wagtail.contrib.simple_translation",
    "wagtail.contrib.sitemaps",
    "wagtail.contrib.table_block",
    "wagtail.contrib.typed_table_block",
    "wagtail.locales",
    "wagtail.embeds",
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.admin",
    "wagtail",
    "modelcluster",
    "taggit",
    # Двухфакторная аутентификация администраторов
    "wagtail_2fa",
    "django_otp",
    "django_otp.plugins.otp_totp",
    # Защита от подбора паролей
    "axes",
    # Django
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
]

MIDDLEWARE = [
    "core.middleware.HealthCheckMiddleware",
    "core.entrance.AdminEntranceMiddleware",  # до остальных: закрытый адрес неотличим от несуществующего
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "core.cachecontrol.CacheControlMiddleware",  # после WhiteNoise: сроки для статики задаёт он сам
    "core.middleware.SecurityHeadersMiddleware",
    "core.middleware.NullByteMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "core.middleware.SiteLocaleMiddleware",  # LocaleMiddleware: без языка в адресе — uz-latn
    # Готовые страницы для анонимных посетителей: после выбора языка, до CSRF и сообщений
    "core.pagecache.PageCacheMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "wagtail_2fa.middleware.VerifyUserMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # AxesMiddleware должен быть последним
    "axes.middleware.AxesMiddleware",
]

AUTHENTICATION_BACKENDS = [
    # AxesStandaloneBackend должен быть первым
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "wagtail.contrib.settings.context_processors.settings",
                "core.context_processors.site_context",
            ],
        },
    },
]

# --------------------------------------------------------------------------
# База данных: PostgreSQL. SQLite допускается только для быстрой локальной
# разработки (см. config/settings/dev.py).
# --------------------------------------------------------------------------

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "reduction"),
        "USER": env("POSTGRES_USER", "reduction"),
        "PASSWORD": env("POSTGRES_PASSWORD", ""),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env_int("POSTGRES_PORT", 5432),
        "CONN_MAX_AGE": env_int("POSTGRES_CONN_MAX_AGE", 60),
        "CONN_HEALTH_CHECKS": True,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Общий кэш всех контейнеров (сайт, планировщик, бот) — таблица в той же базе данных:
# отдельный сервис кэша не нужен. Таблицу создаёт миграция core.0007.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache",
        "TIMEOUT": 600,
        "OPTIONS": {"MAX_ENTRIES": env_int("CACHE_MAX_ENTRIES", 3000), "CULL_FREQUENCY": 4},
    },
    # Wagtail кэширует сведения о миниатюрах изображений; держим их в памяти процесса, как раньше,
    # чтобы не писать в общую таблицу при каждой новой миниатюре.
    "renditions": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "TIMEOUT": 600,
        "OPTIONS": {"MAX_ENTRIES": 2000},
    },
}

# Сколько секунд хранится готовая страница для анонимных посетителей (core.pagecache).
# Любая публикация сбрасывает кэш сразу; таймаут ограничивает только то, что меняется само
# со временем (статус тендера по сроку и т. п.). 0 — кэш страниц выключен.
PAGE_CACHE_SECONDS = env_int("PAGE_CACHE_SECONDS", 300)

# --------------------------------------------------------------------------
# Пароли
# --------------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --------------------------------------------------------------------------
# Языки. Четыре полноценных языковые версии; у каждой страницы своя копия
# на каждом языке (Wagtail i18n). Коды соответствуют BCP 47:
# uz-Latn / uz-Cyrl — узбекский в латинице и кириллице.
# --------------------------------------------------------------------------

LANGUAGE_CODE = "uz-latn"

LANGUAGES = [
    ("uz-latn", "Özbekça"),
    ("uz-cyrl", "Ўзбекча"),
    ("ru", "Русский"),
    ("en", "English"),
]

WAGTAIL_I18N_ENABLED = True
WAGTAIL_CONTENT_LANGUAGES = LANGUAGES

# Язык интерфейса административной панели выбирает сам сотрудник.
WAGTAILADMIN_PERMITTED_LANGUAGES = [
    ("ru", "Русский"),
    ("uz", "Özbekça"),
    ("en", "English"),
]

LOCALE_PATHS = [BASE_DIR / "locale"]

TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

LANGUAGE_COOKIE_NAME = "lang"
LANGUAGE_COOKIE_SECURE = False  # переопределяется в production
LANGUAGE_COOKIE_SAMESITE = "Lax"

# --------------------------------------------------------------------------
# Статика и медиа
# --------------------------------------------------------------------------

STATIC_URL = "/static/"
STATIC_ROOT = Path(env("STATIC_ROOT", str(BASE_DIR / "staticfiles")))
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Ограничения на размер запроса. Сами файлы ограничиваются ниже и в Nginx.
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
# Права на загруженные файлы: изображения читает Nginx из другого контейнера
# (другой пользователь), поэтому файлы доступны на чтение всем. Каталог
# документов Nginx не отдаёт (404): документы выдаёт только Django с проверкой
# прав доступа. Эти же права использует collectstatic.
FILE_UPLOAD_PERMISSIONS = 0o644
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o755
# Видео для блога: предел размера файла (Nginx пропускает загрузку видео до 520 МБ,
# см. deploy/nginx/reduction.conf). Временный файл загрузки — на томе media,
# а не в /tmp (в контейнере /tmp находится в оперативной памяти).
VIDEO_MAX_UPLOAD_MB = env_int("VIDEO_MAX_UPLOAD_MB", 500)
FILE_UPLOAD_TEMP_DIR = env("FILE_UPLOAD_TEMP_DIR", str(MEDIA_ROOT / ".upload-tmp"))

# --------------------------------------------------------------------------
# Wagtail
# --------------------------------------------------------------------------

WAGTAIL_SITE_NAME = "reduction.uz"

# Адрес админки. На сервере задайте случайный (DJANGO_ADMIN_PATH, например результат
# `openssl rand -hex 12`), чтобы вход в CMS нельзя было найти перебором /admin/, /cms/ и т. п.
ADMIN_PATH = (env("DJANGO_ADMIN_PATH", "admin") or "admin").strip("/")
if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", ADMIN_PATH):
    raise ImproperlyConfigured("DJANGO_ADMIN_PATH: только латинские буквы, цифры, «-» и «_» (до 64 символов)")
ADMIN_URL_PREFIX = f"/{ADMIN_PATH}/"
# Пускать в админку только через SSH-соединение с сервером (core.entrance, docs/DEPLOYMENT.md).
ADMIN_TUNNEL_ONLY = env_bool("ADMIN_TUNNEL_ONLY", False)
WAGTAILADMIN_BASE_URL = env("WAGTAILADMIN_BASE_URL", "http://localhost:8000")

WAGTAILSEARCH_BACKENDS = {
    "default": {"BACKEND": "wagtail.search.backends.database"},
}

# Изображения: только растровые форматы. SVG запрещён (риск XSS).
WAGTAILIMAGES_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]
WAGTAILIMAGES_MAX_UPLOAD_SIZE = 10 * 1024 * 1024
WAGTAILIMAGES_MAX_IMAGE_PIXELS = 64_000_000

# Документы: только офисные форматы и PDF. Исполняемые файлы, HTML, SVG запрещены.
WAGTAILDOCS_EXTENSIONS = ["pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "rtf", "txt"]
# Документы отдаются через Django с заголовками Content-Disposition и CSP sandbox.
WAGTAILDOCS_SERVE_METHOD = "serve_view"
WAGTAILDOCS_INLINE_CONTENT_TYPES = ["application/pdf", "text/plain"]
WAGTAILDOCS_BLOCK_EMBEDDED_CONTENT = True

# Опубликованные файлы не заменяются: новая редакция — новый файл (core/published_files.py)
WAGTAILIMAGES_IMAGE_FORM_BASE = "core.media_forms.ImageForm"
WAGTAILDOCS_DOCUMENT_FORM_BASE = "core.media_forms.DocumentForm"

# Публичная регистрация отсутствует; сброс пароля работает только при настроенной почте.
WAGTAIL_PASSWORD_RESET_ENABLED = bool(env("EMAIL_HOST"))
WAGTAILADMIN_COMMENTS_ENABLED = True
WAGTAIL_WORKFLOW_ENABLED = True
WAGTAIL_MODERATION_ENABLED = True
WAGTAIL_ENABLE_UPDATE_CHECK = False
WAGTAILADMIN_RICH_TEXT_EDITORS = {
    "default": {
        "WIDGET": "wagtail.admin.rich_text.DraftailRichTextArea",
        "OPTIONS": {
            "features": [
                "h2",
                "h3",
                "h4",
                "bold",
                "italic",
                "ol",
                "ul",
                "hr",
                "link",
                "document-link",
                "blockquote",
                "superscript",
                "subscript",
            ]
        },
    }
}

# Двухфакторная аутентификация (TOTP). В production обязательна.
WAGTAIL_2FA_REQUIRED = env_bool("WAGTAIL_2FA_REQUIRED", False)
WAGTAIL_2FA_OTP_TOTP_NAME = "reduction.uz"

# --------------------------------------------------------------------------
# Защита от перебора паролей (django-axes)
# --------------------------------------------------------------------------

AXES_FAILURE_LIMIT = env_int("AXES_FAILURE_LIMIT", 5)
AXES_COOLOFF_TIME = env_int("AXES_COOLOFF_HOURS", 1)  # часы
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_CLIENT_IP_CALLABLE = "core.security.client_ip"
AXES_LOCKOUT_TEMPLATE = "core/lockout.html"
# Количество доверенных обратных прокси перед приложением (Nginx = 1).
TRUSTED_PROXY_COUNT = env_int("TRUSTED_PROXY_COUNT", 0)

# --------------------------------------------------------------------------
# Безопасность (общие значения; production ужесточает)
# --------------------------------------------------------------------------

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 12  # 12 часов
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "SAMEORIGIN"  # предпросмотр Wagtail использует iframe того же сайта
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

# Content-Security-Policy для публичной части сайта (core.middleware).
# Административная панель Wagtail исключена: она использует встроенные скрипты.
CSP_FRAME_SOURCES = [
    "https://www.youtube-nocookie.com",
    "https://www.youtube.com",
    "https://player.vimeo.com",
    "https://yandex.uz",
    "https://yandex.ru",
    "https://yandex.com",
    "https://www.google.com",
]
CSP_EXEMPT_PREFIXES = [ADMIN_URL_PREFIX]

# --------------------------------------------------------------------------
# Почта (необязательно)
# --------------------------------------------------------------------------

EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "noreply@reduction.uz")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# --------------------------------------------------------------------------
# Антикоррупционный Telegram-бот (antikor)
# --------------------------------------------------------------------------
# Обычно токен, ID группы и ID ответственных задаются в админке
# («Настройки» → «Telegram-бот (антикоррупция)»). Переменные окружения, если заданы,
# имеют приоритет над админкой. Ключ шифрования — только в переменной окружения.


def env_telegram_ids(name: str) -> list[int]:
    """Список Telegram ID через запятую; ошибка в значении останавливает запуск с понятным текстом."""
    result = []
    for item in env_list(name):
        try:
            result.append(int(item))
        except ValueError:
            raise ImproperlyConfigured(f"{name}: «{item}» — не число (нужны Telegram ID через запятую)") from None
    return result


TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", "")
_group_ids = env_telegram_ids("TELEGRAM_GROUP_ID")
TELEGRAM_GROUP_ID = _group_ids[0] if _group_ids else None
TELEGRAM_REVIEWER_IDS = env_telegram_ids("TELEGRAM_REVIEWER_IDS")
# Прежняя переменная (до перехода на группу): ID сотрудника считается ответственным.
TELEGRAM_OPERATOR_CHAT_ID = (env_telegram_ids("TELEGRAM_OPERATOR_CHAT_ID") or [None])[0]
TELEGRAM_API_BASE = env("TELEGRAM_API_BASE", "https://api.telegram.org")

# Ключ шифрования персональных данных обращений (Fernet, 44 символа). Обязателен:
# без него приложение не проходит проверку `manage.py check` и не запускается.
# Сгенерировать: python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
ANTIKOR_ENCRYPTION_KEY = env("ANTIKOR_ENCRYPTION_KEY", "")
# Прежние ключи (через запятую) — только на время смены ключа, см. docs/TELEGRAM_BOT.md
ANTIKOR_ENCRYPTION_OLD_KEYS = env_list("ANTIKOR_ENCRYPTION_OLD_KEYS")

# --------------------------------------------------------------------------
# Журналирование: в stdout (собирается Docker)
# --------------------------------------------------------------------------

LOG_LEVEL = env("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "axes": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django_tasks": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}
