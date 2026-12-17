from django.shortcuts import render
from django.utils.translation import gettext as _
from wagtail.models import Locale, Page

from core.uzlatin import to_new_latin
from news.models import paginate

MAX_QUERY_LENGTH = 200


def search(request):
    query = (request.GET.get("q") or "").strip()[:MAX_QUERY_LENGTH]
    results = None
    if query:
        locale = Locale.get_active()
        pages = Page.objects.live().public().filter(locale=locale).specific()
        # Узбекская латиница на сайте — с буквами Ö, Ğ, Ş, Ç; запрос, набранный по-старому
        # («shahar», «oʻzbek»), приводим к ним, чтобы он находил те же страницы.
        search_query = to_new_latin(query) if locale.language_code == "uz-latn" else query
        results = paginate(request, pages.search(search_query, operator="and"), per_page=15)
    return render(
        request,
        "search/search.html",
        {"query": query, "results": results, "seo_title": _("Search")},
    )
