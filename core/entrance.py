"""Закрытый вход в админку: только через SSH-соединение с сервером.

Nginx слушает второй порт (8443), опубликованный лишь на 127.0.0.1 сервера: попасть на него
можно, только войдя на сервер по SSH-ключу. Для запросов с этого порта Nginx ставит заголовок
``X-Admin-Entrance``, для всех остальных — убирает его, поэтому подделать заголовок нельзя.

При ``ADMIN_TUNNEL_ONLY`` адреса входа для запросов из интернета ведут себя как любая
несуществующая страница: те же код 404, заголовки, язык и содержимое.
"""

import re

from django.conf import settings
from django.core.exceptions import MiddlewareNotUsed

ENTRANCE_HEADER = "HTTP_X_ADMIN_ENTRANCE"

# Вторая форма входа, которую добавляет Wagtail (для закрытых страниц): /_util/login/, /ru/_util/login/.
FRONTEND_LOGIN_RE = re.compile(r"^/(?:[\w-]+/)?_util/login/")

# Адрес, которого на сайте нет: дальше запрос обрабатывается как обычная ошибка 404.
MISSING_PATH = "/_closed/"


def is_staff_path(path: str) -> bool:
    return path.startswith(settings.ADMIN_URL_PREFIX) or bool(FRONTEND_LOGIN_RE.match(path))


class AdminEntranceMiddleware:
    def __init__(self, get_response):
        if not settings.ADMIN_TUNNEL_ONLY:
            raise MiddlewareNotUsed
        self.get_response = get_response

    def __call__(self, request):
        if request.META.get(ENTRANCE_HEADER) != "1" and is_staff_path(request.path_info):
            request.path = request.path_info = MISSING_PATH
        return self.get_response(request)
