from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.contrib.sitemaps.views import sitemap
from wagtail.documents import urls as wagtaildocs_urls

from core import views as core_views
from core.sitemaps import MultilingualSitemap
from search import views as search_views

urlpatterns = [
    path(f"{settings.ADMIN_PATH}/", include(wagtailadmin_urls)),  # адрес задаёт DJANGO_ADMIN_PATH
    path("documents/", include(wagtaildocs_urls)),
    path("sitemap.xml", sitemap, {"sitemaps": {"pages": MultilingualSitemap}}, name="sitemap"),
    path("robots.txt", core_views.robots_txt, name="robots_txt"),
    path("favicon.ico", core_views.favicon, name="favicon"),
    path("speculation-rules.json", core_views.speculation_rules, name="speculation_rules"),
    path("assistant/", include("assistant.urls")),  # окно «Помощник» обращается сюда
    # Старый сайт использовал префиксы /uz/ и /kaa/: постоянное перенаправление на новую главную.
    re_path(r"^(?:uz|kaa)(?:/.*)?$", RedirectView.as_view(url="/", permanent=True)),
]

urlpatterns += i18n_patterns(
    path("search/", search_views.search, name="search"),
    path(
        "translation-missing/<int:page_id>/",
        core_views.translation_missing,
        name="translation_missing",
    ),
    path("", include(wagtail_urls)),
    # Узбекская латиница (язык по умолчанию) — без префикса: reduction.uz/, reduction.uz/search/.
    # Остальные языки — /uz-cyrl/, /ru/, /en/.
    prefix_default_language=False,
)

if settings.DEBUG:
    from django.conf.urls.static import static

    urlpatterns = static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT) + urlpatterns

handler404 = "core.views.page_not_found"
handler500 = "core.views.server_error"
