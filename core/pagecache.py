"""Кэш готовых страниц для посетителей без входа в систему.

Публичная страница одинакова для всех анонимных посетителей, поэтому готовый HTML
сохраняется в общем кэше (таблица в PostgreSQL) и отдаётся повторно без обращения
к шаблонам и дереву страниц: ответ занимает миллисекунды вместо сотен.

Свежесть:

* любое изменение содержимого (публикация, снятие с публикации, перенос страницы,
  сохранение настроек сайта, изображений, документов) меняет «версию содержимого», и все
  ранее сохранённые страницы сразу перестают использоваться;
* то, что меняется со временем само (статус тендера по сроку, «ближайшие события»),
  обновляется не позже чем через ``PAGE_CACHE_SECONDS``;
* при каждом развёртывании версия меняется командой ``clear_page_cache``.

Кэш не используется, если в запросе есть cookie сессии (сотрудник вошёл в админку или
ввёл пароль закрытой страницы), для поиска, админки, документов и любых ответов,
кроме обычной HTML-страницы со статусом 200 без cookie.
"""

import hashlib
import logging
import re
import uuid
import zlib

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponse
from django.utils import translation
from django.utils.cache import cc_delim_re

logger = logging.getLogger(__name__)

VERSION_KEY = "pagecache:version"

# Параметры адреса, от которых зависит содержимое страниц (пагинация и фильтры).
# Адреса с любыми другими параметрами не кэшируются: случайные ?x=… не засоряют кэш.
ALLOWED_PARAMS = frozenset({"page", "category", "year", "status"})
PARAM_VALUE_RE = re.compile(r"^[\w-]{0,40}$")

# Модели, изменение которых меняет публичные страницы.
CONTENT_APPS = frozenset({"core", "home", "pages", "news", "site_documents", "tenders", "blog"})
CONTENT_MODELS = frozenset(
    {
        "antikor.telegrambotsettings",
        "assistant.answer",
        "assistant.answerlink",
        "assistant.legalsource",
        "assistant.assistantsettings",
        "wagtailcore.page",
        "wagtailcore.site",
        "wagtailcore.locale",
        "wagtailcore.pageviewrestriction",
        "wagtailcore.collectionviewrestriction",
        "wagtailimages.image",
        "wagtaildocs.document",
        "taggit.tag",
    }
)

# Заголовки, которые добавляют внешние middleware при каждом ответе: в кэш не кладём.
SKIP_HEADERS = frozenset({"set-cookie", "vary", "content-language"})


# Сколько секунд Nginx может отдавать устаревшую копию: пока страница обновляется и если приложение
# не отвечает. Посетителям этот заголовок не передаётся (deploy/nginx/reduction.conf).
NGINX_STALE = "stale-while-revalidate=20, stale-if-error=300"


def _mark(response, status: str):
    """Сообщить Nginx, что страница одинакова для всех и её можно ненадолго сохранить."""
    response["X-Cache"] = status
    if not response.has_header("Cache-Control"):
        response["Cache-Control"] = NGINX_STALE
    return response


def cache_seconds() -> int:
    return int(getattr(settings, "PAGE_CACHE_SECONDS", 0) or 0)


def _skipped_prefixes() -> tuple[str, ...]:
    return (
        settings.ADMIN_URL_PREFIX,
        "/documents/",
        "/assistant/",
        "/healthz/",
        settings.STATIC_URL,
        settings.MEDIA_URL,
    )


def current_version() -> str:
    """Версия содержимого. Если ключ пропал (очистка кэша), создаётся новая случайная версия:
    старые записи при этом гарантированно не используются."""
    version = cache.get(VERSION_KEY)
    if version is None:
        new = uuid.uuid4().hex
        cache.add(VERSION_KEY, new, None)
        version = cache.get(VERSION_KEY) or new
    return version


def bump_version() -> None:
    """Сделать все сохранённые страницы устаревшими. Сбой кэша не мешает работе сайта."""
    try:
        cache.set(VERSION_KEY, uuid.uuid4().hex, None)
    except Exception:  # noqa: BLE001 — кэш недоступен: страницы устареют по таймауту
        logger.warning("Не удалось сбросить кэш страниц", exc_info=True)


def schedule_bump(**kwargs) -> None:
    """Сбросить кэш после фиксации транзакции (иначе страница могла бы закэшироваться старой)."""
    transaction.on_commit(bump_version)


def _model_changed(sender, **kwargs) -> None:
    meta = getattr(sender, "_meta", None)
    if meta is None:
        return
    if meta.app_label in CONTENT_APPS or meta.label_lower in CONTENT_MODELS:
        schedule_bump()


def connect_signals() -> None:
    from django.db.models.signals import m2m_changed, post_delete, post_save
    from wagtail.signals import page_published, page_unpublished, post_page_move

    for signal in (page_published, page_unpublished, post_page_move):
        signal.connect(schedule_bump, dispatch_uid=f"pagecache-{id(signal)}")
    for signal in (post_save, post_delete, m2m_changed):
        signal.connect(_model_changed, dispatch_uid=f"pagecache-model-{id(signal)}")


def _cacheable_request(request) -> bool:
    if request.method != "GET":
        return False
    path = request.path_info
    if path.startswith(_skipped_prefixes()):
        return False
    # Поиск: результаты зависят от запроса, в кэше они только мешали бы.
    if path.rstrip("/").endswith("/search") or path == "/search/":
        return False
    cookies = request.COOKIES
    if settings.SESSION_COOKIE_NAME in cookies or "messages" in cookies:
        return False
    for key in request.GET:
        values = request.GET.getlist(key)
        if key not in ALLOWED_PARAMS or len(values) != 1 or not PARAM_VALUE_RE.match(values[0]):
            return False
    return True


def _cacheable_response(request, response) -> bool:
    if response.status_code != 200 or response.streaming:
        return False
    if not response.get("Content-Type", "").startswith("text/html"):
        return False
    if response.cookies or response.has_header("Set-Cookie"):
        return False
    vary = {v.strip().lower() for v in cc_delim_re.split(response.get("Vary", "")) if v.strip()}
    if "cookie" in vary or "*" in vary:
        return False
    cache_control = response.get("Cache-Control", "").lower()
    if any(word in cache_control for word in ("private", "no-store", "no-cache")):
        return False
    session = getattr(request, "session", None)
    return not (session is not None and session.modified)


def _key(request, version: str) -> str:
    raw = f"{request.scheme}://{request.get_host()}{request.get_full_path()}"
    digest = hashlib.sha256(raw.encode()).hexdigest()
    language = translation.get_language() or ""
    return f"pagecache:{version}:{language}:{digest}"


class PageCacheMiddleware:
    """Отдаёт сохранённую копию страницы анонимному посетителю или сохраняет новую.

    Стоит после SiteLocaleMiddleware (язык уже выбран по адресу) и до CSRF и сообщений:
    их cookie видны здесь, и такие ответы не сохраняются. Заголовки безопасности
    (CSP, HSTS и др.) добавляют внешние middleware — и к сохранённой копии тоже.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        seconds = cache_seconds()
        if seconds <= 0 or not _cacheable_request(request):
            return self.get_response(request)
        try:
            key = _key(request, current_version())
            stored = cache.get(key)
        except Exception:  # noqa: BLE001 — кэш недоступен: страница строится как обычно
            logger.warning("Кэш страниц недоступен", exc_info=True)
            return self.get_response(request)
        if stored is not None:
            try:
                status, headers, body = stored
                response = HttpResponse(zlib.decompress(body), status=status)
                for name, value in headers:
                    response[name] = value
                return _mark(response, "HIT")
            except (TypeError, ValueError, zlib.error):
                logger.warning("Повреждённая запись кэша страниц", exc_info=True)
        response = self.get_response(request)
        if _cacheable_response(request, response):
            headers = [(k, v) for k, v in response.items() if k.lower() not in SKIP_HEADERS]
            try:
                cache.set(key, (response.status_code, headers, zlib.compress(response.content, 6)), seconds)
            except Exception:  # noqa: BLE001
                logger.warning("Не удалось сохранить страницу в кэш", exc_info=True)
            else:
                _mark(response, "MISS")
        return response
