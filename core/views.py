from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import translation
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET
from wagtail.models import Page

from .languages import LANGUAGE_META


@require_GET
def translation_missing(request, page_id: int):
    """Страница-уведомление: материала на выбранном языке пока нет."""
    try:
        page = Page.objects.live().public().get(pk=page_id).specific
    except Page.DoesNotExist as exc:
        raise Http404 from exc
    current = (translation.get_language() or "").lower()
    available = []
    for item in page.get_translations(inclusive=True).live().public().select_related("locale"):
        code = item.locale.language_code
        if code == current:
            # Перевод всё-таки есть (например, опубликован только что)
            return redirect(item.get_url(request))
        available.append(
            {
                "page": item,
                "url": item.get_url(request),
                "label": LANGUAGE_META[code]["name_local"],
                "hreflang": LANGUAGE_META[code]["hreflang"],
            }
        )
    order = [code for code, _ in settings.LANGUAGES]
    available.sort(key=lambda a: order.index(a["page"].locale.language_code))
    return render(
        request,
        "core/translation_missing.html",
        {"source_page": page, "available": available},
        status=404,
    )


@require_GET
@cache_control(max_age=86400, public=True)
def robots_txt(request):
    lines = [
        # Адрес админки сюда не пишем: robots.txt читает кто угодно.
        "User-agent: *",
        "Disallow: /search/",
        "Disallow: /*/search/",
        "Disallow: /translation-missing/",
        "Disallow: /*/translation-missing/",
        "",
        f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


def page_not_found(request, exception=None):
    return render(request, "404.html", status=404)


def server_error(request):
    # Без контекста и запросов к БД: страница должна отрисоваться даже при сбое.
    from django.template import loader

    template = loader.get_template("500.html")
    return HttpResponse(template.render({}), status=500)
