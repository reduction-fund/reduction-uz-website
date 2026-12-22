"""Служебные middleware: проверка работоспособности, заголовки безопасности, язык по умолчанию."""

from django.conf import settings
from django.db import DatabaseError, connection
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponsePermanentRedirect
from django.middleware.locale import LocaleMiddleware
from django.utils import translation
from django.utils.encoding import escape_uri_path

HEALTHCHECK_PATH = "/healthz/"


class HealthCheckMiddleware:
    """Отвечает на /healthz/ до проверки Host и HTTPS-редиректа.

    Healthcheck контейнера обращается к приложению напрямую (Host: 127.0.0.1),
    поэтому ответ формируется раньше, чем Django проверит ALLOWED_HOSTS.
    Наружу ответ не раскрывает ничего, кроме статуса.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != HEALTHCHECK_PATH or request.method not in ("GET", "HEAD"):
            return self.get_response(request)
        try:
            connection.ensure_connection()
        except DatabaseError:
            response = HttpResponse("database unavailable", status=503, content_type="text/plain")
        else:
            response = HttpResponse("ok", content_type="text/plain")
        response["Cache-Control"] = "no-store"
        return response


class NullByteMiddleware:
    """Отвечает 400 на адреса с нулевым байтом (``%00``).

    PostgreSQL не хранит такой символ, и любой фильтр, поиск или путь страницы с ним
    завершался бы ошибкой 500. В настоящих ссылках сайта его не бывает.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if "\x00" in request.path_info or "%00" in request.META.get("QUERY_STRING", ""):
            return HttpResponseBadRequest("Bad request", content_type="text/plain")
        return self.get_response(request)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        frames = " ".join(getattr(settings, "CSP_FRAME_SOURCES", []))
        self.csp = "; ".join(
            [
                "default-src 'self'",
                "script-src 'self'",
                "style-src 'self'",
                "img-src 'self' data:",
                "font-src 'self'",
                "connect-src 'self'",
                f"frame-src 'self' {frames}".strip(),
                "object-src 'none'",
                "base-uri 'self'",
                "form-action 'self'",
                "frame-ancestors 'self'",
                "upgrade-insecure-requests",
            ]
        )
        self.exempt = tuple(getattr(settings, "CSP_EXEMPT_PREFIXES", [settings.ADMIN_URL_PREFIX]))
        self.permissions_policy = (
            "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=(), browsing-topics=()"
        )

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", self.permissions_policy)
        if not request.path.startswith(self.exempt) and "Content-Security-Policy" not in response:
            content_type = response.headers.get("Content-Type", "")
            if content_type.startswith("text/html"):
                response.headers["Content-Security-Policy"] = self.csp
                # Предзагрузка страниц по наведению на ссылку (core.views.speculation_rules)
                response.headers.setdefault("Speculation-Rules", '"/speculation-rules.json"')
        return response


class SiteLocaleMiddleware(LocaleMiddleware):
    """Язык публичной части без префикса в адресе — всегда узбекский (латиница).

    Стандартный LocaleMiddleware выбирает язык по cookie и заголовку
    Accept-Language: браузер с русским интерфейсом открыл бы reduction.uz
    на русском. По требованию заказчика адрес без языка (``/``, ``/search/``
    и т. п.) — это узбекская латиница (LANGUAGE_CODE), а адреса с префиксом
    ``/uz-latn/`` постоянно перенаправляются на адрес без него. Админка и служебные адреса
    по-прежнему следуют настройкам браузера сотрудника.
    """

    @staticmethod
    def staff_prefixes() -> tuple[str, ...]:
        return (settings.ADMIN_URL_PREFIX, "/documents/")

    def process_request(self, request):
        # Узбекская латиница живёт без префикса: /uz-latn/… → /… (старые ссылки и закладки).
        default_prefix = f"/{settings.LANGUAGE_CODE}"
        path = request.path_info
        if path.lower() == default_prefix or path.lower().startswith(default_prefix + "/"):
            # Ровно одна косая черта в начале: адрес «//…» браузер понял бы как другой сайт.
            target = escape_uri_path("/" + path[len(default_prefix) :].lstrip("/\\"))
            query = request.META.get("QUERY_STRING", "")
            return HttpResponsePermanentRedirect(f"{target}?{query}" if query else target)
        if path.startswith(self.staff_prefixes()):
            # Без префикса LocaleMiddleware выбрал бы язык по умолчанию: сотрудникам — язык браузера.
            translation.activate(translation.get_language_from_request(request))
            request.LANGUAGE_CODE = translation.get_language()
            return None
        super().process_request(request)
        if not translation.get_language_from_path(path):
            translation.activate(settings.LANGUAGE_CODE)
            request.LANGUAGE_CODE = translation.get_language()
        return None
