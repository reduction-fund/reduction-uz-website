"""Закрытый вход в админку: только через SSH-соединение с сервером.

Nginx слушает второй порт (8443), опубликованный лишь на 127.0.0.1 сервера: попасть на него
можно, только войдя на сервер по SSH-ключу. Для запросов с этого порта Nginx ставит заголовок
``X-Admin-Entrance``, для всех остальных — убирает его, поэтому подделать заголовок нельзя.

При ``ADMIN_TUNNEL_ONLY`` адреса входа для запросов из интернета ведут себя как любая
несуществующая страница: код, заголовки, перенаправления и содержимое те же. Для этого слово
в адресе на время обработки меняется на другое той же длины, а в готовом ответе возвращается.
"""

import re

from django.conf import settings
from django.core.exceptions import MiddlewareNotUsed

ENTRANCE_HEADER = "HTTP_X_ADMIN_ENTRANCE"

# Вторая форма входа, которую добавляет Wagtail (для закрытых страниц): /_util/login/, /ru/_util/login/.
FRONTEND_LOGIN_RE = re.compile(r"^/(?:[\w-]+/)?_util/(login)/")


def staff_word(path: str) -> str | None:
    """Слово, которое делает адрес служебным, или None для обычного адреса."""
    if path.startswith(settings.ADMIN_URL_PREFIX):
        return settings.ADMIN_URL_PREFIX.strip("/")
    match = FRONTEND_LOGIN_RE.match(path)
    return match[1] if match else None


class AdminEntranceMiddleware:
    def __init__(self, get_response):
        if not settings.ADMIN_TUNNEL_ONLY:
            raise MiddlewareNotUsed
        self.get_response = get_response

    def __call__(self, request):
        word = staff_word(request.path_info)
        if word is None or request.META.get(ENTRANCE_HEADER) == "1":
            return self.get_response(request)
        other = "x" * len(word)
        request.path = request.path_info = request.path_info.replace(word, other, 1)
        response = self.get_response(request)
        if response.has_header("Location"):
            response["Location"] = response["Location"].replace(other, word)
        if not response.streaming:
            response.content = response.content.replace(other.encode(), word.encode())
        return response
