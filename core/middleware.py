"""Служебные middleware: проверка работоспособности и заголовки безопасности."""

from django.conf import settings
from django.db import DatabaseError, connection
from django.http import HttpResponse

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
        self.exempt = tuple(getattr(settings, "CSP_EXEMPT_PREFIXES", ["/admin/"]))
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
        return response
