from django.shortcuts import render
from django.utils.translation import gettext as _
from wagtail.models import Locale, Page

from news.models import paginate

MAX_QUERY_LENGTH = 200


def search(request):
    query = (request.GET.get("q") or "").strip()[:MAX_QUERY_LENGTH]
    results = None
    if query:
        pages = Page.objects.live().public().filter(locale=Locale.get_active()).specific()
        results = paginate(request, pages.search(query, operator="and"), per_page=15)
    return render(
        request,
        "search/search.html",
        {"query": query, "results": results, "seo_title": _("Search")},
    )
