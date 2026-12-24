"""Кому разрешено хранить ответ: браузеру, Nginx или внешнему кешу (CDN).

CDN решает это по заголовку Cache-Control, а если его нет — по расширению в адресе: файл .pdf из раздела
под паролем он сохранил бы и отдал любому. Поэтому заголовок есть у каждого ответа приложения:

* ``private, no-store`` — личное: админка, документы, всё для вошедших сотрудников и для тех, кто ввёл
  пароль закрытого раздела, ответы с cookie. Не хранит никто. Документы — все: открытый документ
  могут снять или закрыть паролем, и копия нигде не должна остаться;
* ``private, no-cache`` — остальное, что строится на каждый запрос: поиск, ошибки, перенаправления,
  карта сайта. Общие кеши не хранят, браузер каждый раз переспрашивает;
* страницы, одинаковые для всех, помечает core.pagecache: их недолго хранит только Nginx;
* явный ``public`` ставят лишь robots.txt и правила предзагрузки, статику обслуживает WhiteNoise.
"""

from django.conf import settings

PERSONAL = "private, no-store"
DYNAMIC = "private, no-cache"
DOCUMENTS_PREFIX = "/documents/"


def _directives(response) -> set[str]:
    return {part.strip().lower() for part in response.get("Cache-Control", "").split(",") if part.strip()}


class CacheControlMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        directives = _directives(response)
        closed = request.path_info.startswith((settings.ADMIN_URL_PREFIX, DOCUMENTS_PREFIX)) or bool(response.cookies)
        signed_in = settings.SESSION_COOKIE_NAME in request.COOKIES and "public" not in directives
        if closed or signed_in:
            if not {"private", "no-store"} <= directives:
                response["Cache-Control"] = PERSONAL
        elif not directives:
            response["Cache-Control"] = DYNAMIC
        return response
