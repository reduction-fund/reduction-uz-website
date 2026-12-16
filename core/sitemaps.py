"""XML-карта сайта со всеми языковыми версиями и ссылками hreflang."""

from django.db.models import Q
from wagtail.contrib.sitemaps import Sitemap
from wagtail.models import Page

from .languages import LANGUAGE_META


class MultilingualSitemap(Sitemap):
    def items(self):
        root = self.get_wagtail_site().root_page
        trees = Q()
        for home in root.get_translations(inclusive=True):
            trees |= Q(path__startswith=home.path)
        return Page.objects.filter(trees).live().public().order_by("path").defer_streamfields().specific()

    def _urls(self, page, protocol, domain):
        urls = []
        last_mods = set()
        for item in self.paginator.page(page).object_list:
            translations = item.get_translations(inclusive=True).live().public().select_related("locale")
            alternates = [
                {
                    "location": t.get_full_url(self.request),
                    "lang_code": LANGUAGE_META.get(t.locale.language_code, {}).get("hreflang", t.locale.language_code),
                }
                for t in translations
            ]
            for url_info in item.get_sitemap_urls(self.request):
                if len(alternates) > 1:
                    url_info["alternates"] = alternates
                urls.append(url_info)
                last_mods.add(url_info.get("lastmod"))
        if last_mods and None not in last_mods:
            self.latest_lastmod = max(last_mods)
        return urls
