"""Вспомогательные функции безопасности."""

from django.conf import settings
from django.http import HttpRequest


def client_ip(request: HttpRequest) -> str | None:
    """IP-адрес клиента с учётом доверенных обратных прокси.

    X-Forwarded-For учитывается только когда приложение стоит за известным
    числом прокси (TRUSTED_PROXY_COUNT). Иначе заголовок можно подделать.
    """
    proxies = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    remote = request.META.get("REMOTE_ADDR")
    if proxies <= 0:
        return remote
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    chain = [part.strip() for part in forwarded.split(",") if part.strip()]
    if len(chain) >= proxies:
        return chain[-proxies]
    return remote
