import importlib
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest
from django.conf import settings
from django.test import Client, RequestFactory, override_settings
from django.urls import reverse

LANGS = ["uz-latn", "uz-cyrl", "ru", "en"]

pytestmark = pytest.mark.django_db


def lang_url(lang, path=""):
    """Адрес на языке: узбекская латиница — без префикса, остальные — /uz-cyrl/, /ru/, /en/."""
    prefix = "" if lang == settings.LANGUAGE_CODE else f"/{lang}"
    return f"{prefix}/{path}"


@pytest.mark.parametrize("accept", ["", "ru", "en-US,en;q=0.9", "uz-Cyrl"])
def test_root_is_uzbek_latin_without_prefix(site_tree, accept):
    # По требованию заказчика reduction.uz — сам сайт на латинице, без /uz-latn/ и без перенаправления
    client = Client(HTTP_ACCEPT_LANGUAGE=accept)
    response = client.get("/")
    assert response.status_code == 200
    assert '<html lang="uz-Latn">' in response.content.decode()
    assert client.get("/search/").status_code == 200
    assert client.get("/fund/about/").status_code == 200


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("/uz-latn/", "/"),
        ("/uz-latn", "/"),
        ("/uz-latn/fund/about/", "/fund/about/"),
        ("/uz-latn/search/?q=a", "/search/?q=a"),
    ],
)
def test_old_uz_latn_prefix_redirects(site_tree, old, new):
    response = Client().get(old)
    assert response.status_code == 301
    assert response["Location"] == new


def test_other_languages_keep_prefix(site_tree):
    html = Client().get("/").content.decode()
    for href in ('href="/uz-cyrl/"', 'href="/ru/"', 'href="/en/"', 'href="/"'):
        assert href in html
    assert 'href="/uz-latn/' not in html


def test_admin_keeps_browser_language(site_tree):
    from django.utils import translation

    from core.middleware import SiteLocaleMiddleware

    request = RequestFactory(HTTP_ACCEPT_LANGUAGE="ru").get("/admin/login/")
    SiteLocaleMiddleware(lambda r: None).process_request(request)
    assert request.LANGUAGE_CODE == "ru"
    translation.deactivate()


@pytest.mark.parametrize("lang", LANGS)
def test_home_page_in_each_language(site_tree, lang):
    response = Client().get(lang_url(lang))
    assert response.status_code == 200
    html = response.content.decode()
    hreflang = {"uz-latn": "uz-Latn", "uz-cyrl": "uz-Cyrl", "ru": "ru", "en": "en"}[lang]
    assert f'<html lang="{hreflang}">' in html
    # Переключатель содержит все четыре языка
    for label in ("Özbekça", "Ўзбекча", "Русский", "English"):
        assert label in html


SECTIONS = ["fund", "activity", "services", "documents", "digital", "press", "contact"]
SUBSECTIONS = [
    "fund/about",
    "fund/leadership",
    "activity/tenders",
    "activity/anti-corruption",
    "services/loan",
    "documents/legislation",
    "documents/repealed",
    "digital/key-indicators",
    "press/news",
    "press/events",
    "press/press-releases",
    "contact/contacts",
    "contact/anti-corruption-appeal",
]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("path", SECTIONS + SUBSECTIONS)
def test_site_structure_exists_in_each_language(site_tree, lang, path):
    assert Client().get(lang_url(lang, f"{path}/")).status_code == 200


def test_site_structure_matches_sitemap(site_tree):
    """7 разделов меню в утверждённом порядке, у каждого — подразделы (на всех языках одинаково)."""
    from home.models import HomePage

    expected_children = {
        "fund": 6,
        "activity": 3,
        "services": 6,
        "documents": 4,
        "digital": 3,
        "press": 10,
        "contact": 5,
    }
    for home in HomePage.objects.all():
        sections = list(home.get_children().live().in_menu())
        assert [s.slug for s in sections] == SECTIONS
        for section in sections:
            assert section.get_children().live().in_menu().count() == expected_children[section.slug]


def test_empty_page_shows_placeholder_not_invented_text(site_tree):
    html = Client().get("/ru/fund/about/").content.decode()
    assert "Раздел готовится" in html


def test_section_page_lists_subsections_and_menu(site_tree):
    html = Client().get("/ru/fund/").content.decode()
    for title in ("Задачи и функции", "Руководство", "Региональные представители"):
        assert title in html
    # Выпадающее меню и карта сайта в подвале содержат подразделы
    home = Client().get("/en/").content.decode()
    assert "Tenders and competitions" in home
    assert "Bank details" in home


def test_external_link_page_goes_to_external_site(site_tree):
    response = Client().get("/ru/services/online-mahalla/")
    assert response.status_code == 302
    assert response["Location"] == "https://online-mahalla.uz/"
    html = Client().get("/ru/services/").content.decode()
    assert 'href="https://online-mahalla.uz/" target="_blank" rel="noopener"' in html


def test_quick_links_on_home_and_bot_link(site_tree):
    from antikor.models import TelegramBotSettings

    html = Client().get("/ru/").content.decode()
    assert "Сообщить о коррупции" in html
    assert 'href="/ru/services/loan/"' in html
    # Ссылка на бота Фонда (в подвале) есть сразу (миграция), ещё до ввода токена
    assert 'href="https://t.me/Jamgarma_antikor_bot"' in html
    bot = TelegramBotSettings.load()
    bot.bot_username = ""
    bot.save()
    html = Client().get("/ru/").content.decode()
    assert "t.me/Jamgarma_antikor_bot" not in html and "{% icon" not in html
    appeal = Client().get("/ru/contact/anti-corruption-appeal/").content.decode()
    assert 'class="button button--light" href="https://t.me/' not in appeal  # кнопки бота нет
    bot.bot_username = "example_test_bot"
    bot.save()
    html = Client().get("/ru/").content.decode()
    assert 'href="https://t.me/example_test_bot"' in html
    appeal = Client().get("/ru/contact/anti-corruption-appeal/").content.decode()
    assert 'class="button button--light" href="https://t.me/example_test_bot"' in appeal


def test_repealed_documents_are_not_on_home(site_tree):
    from django.utils import timezone
    from wagtail.models import Locale

    from documents.models import DocumentIndexPage, DocumentPage

    ru = Locale.objects.get(language_code="ru")
    for slug, title in (("legislation", "Действующий тестовый акт"), ("repealed", "Утративший силу тестовый акт")):
        index = DocumentIndexPage.objects.get(locale=ru, slug=slug)
        doc = DocumentPage(title=title, slug=f"doc-{slug}", doc_date=timezone.localdate())
        index.add_child(instance=doc)
        doc.save_revision().publish()
    html = Client().get("/ru/").content.decode()
    assert "Действующий тестовый акт" in html
    assert "Утративший силу тестовый акт" not in html


def test_page_tree_is_consistent(site_tree):
    """После bootstrap_site счётчики потомков в дереве страниц совпадают с действительностью."""
    from wagtail.models import Page

    for page in Page.objects.all():
        assert page.numchild == Page.objects.child_of(page).count(), page.url_path


def test_interface_is_translated(site_tree):
    html = Client().get("/uz-cyrl/").content.decode()
    assert "Расмий веб-сайт" in html
    assert "Official website" not in html
    html = Client().get("/").content.decode()
    assert "Rasmiy veb-sayt" in html


def test_official_website_label_only_in_footer(site_tree):
    html = Client().get("/ru/").content.decode()
    header, _, rest = html.partition("</header>")
    main, _, footer = rest.partition('<footer class="site-footer">')
    assert "Официальный веб-сайт" not in header
    assert "Официальный веб-сайт" not in main
    assert footer.count("Официальный веб-сайт") == 1


def test_fund_contacts_and_social_links(site_tree):
    html = Client().get("/ru/").content.decode()
    for url in (
        "https://t.me/maqsadlijamgarma",
        "https://www.instagram.com/maqsadlijamgarma/",
        "https://www.facebook.com/maqsadlijamgarma",
        "https://www.youtube.com/@Maqsadlijamgarma",
    ):
        assert html.count(f'href="{url}"') == 2  # в шапке и в подвале
    assert "info@reduction.uz" in html and "+998 71 238 69 96" in html
    assert "#telegram" in html and "#youtube" in html  # иконки соцсетей
    contacts = Client().get("/ru/contact/contacts/").content.decode()
    assert "улица Караташ" in contacts and "Дружба народов" in contacts
    assert 'href="https://t.me/Jamgarma_antikor_bot"' in contacts
    latin = Client().get("/contact/contacts/").content.decode()
    assert "Toşkent şahri, Qoratoş köçasi" in latin


def test_language_menu_lists_all_languages(site_tree):
    html = Client().get("/en/").content.decode()
    assert 'class="lang-menu__toggle"' in html and 'aria-controls="lang-menu-panel"' in html
    assert '<span class="lang-menu__current">English</span>' in html
    for code in LANGS:
        assert f'href="{lang_url(code)}"' in html
    # В списке только названия языков, без кодов «ÖZ», «RU»
    panel = html.split('id="lang-menu-panel"', 1)[1].split("</nav>", 1)[0]
    assert "lang-switcher__short" not in panel and "lang-switcher__check" not in panel
    for label in ("Özbekça", "Ўзбекча", "Русский", "English"):
        assert f'<span class="lang-switcher__full">{label}</span>' in panel


def test_anticorruption_block_only_on_appeal_page(site_tree):
    for lang in LANGS:
        home = Client().get(lang_url(lang)).content.decode()
        assert 'class="anticor' not in home
    appeal = Client().get("/ru/contact/anti-corruption-appeal/").content.decode()
    assert 'class="anticor anticor--page"' in appeal and "+998 71 238 69 96" in appeal
    assert appeal.count('href="https://t.me/Jamgarma_antikor_bot"') == 2  # блок и подвал, без дубля
    assert 'class="bot-card"' not in appeal
    assert 'class="button button--light" href="https://t.me/Jamgarma_antikor_bot"' in appeal
    latin = Client().get("/contact/anti-corruption-appeal/").content.decode()
    assert 'class="anticor anticor--page"' in latin
    other = Client().get("/ru/contact/contacts/").content.decode()
    assert 'class="anticor' not in other


@pytest.mark.parametrize("lang", ["uz-latn"])
def test_uzbek_latin_uses_new_letters(site_tree, lang):
    from core.uzlatin import needs_conversion

    html = Client().get(lang_url(lang)).content.decode()
    assert "Özbekça" in html and "Bosh sahifa" not in html
    assert "Jamğarma haqida" in html
    body = html.partition("<body")[2]
    for old in ("oʻ", "gʻ", "Oʻ", "Gʻ"):
        assert old not in body
    assert not needs_conversion("Jamğarma haqida")


def test_hreflang_alternates_on_home(site_tree):
    html = Client().get("/ru/").content.decode()
    for code in ("uz-Latn", "uz-Cyrl", "ru", "en", "x-default"):
        assert f'hreflang="{code}" href="http://testserver/' in html
    assert '<link rel="canonical" href="http://testserver/ru/">' in html


def test_news_page_renders(ru_news):
    response = Client().get("/ru/press/news/test-news/")
    assert response.status_code == 200
    html = response.content.decode()
    assert "Тестовая новость о работе фонда" in html
    assert '"@type": "NewsArticle"' in html
    assert 'property="og:type" content="article"' in html


def test_cover_alt_text_is_per_language_page(ru_news):
    import re

    from wagtail.images.models import Image
    from wagtail.images.tests.utils import get_test_image_file

    image = Image.objects.create(title="photo-0001.jpg", file=get_test_image_file())
    ru_news.cover = image
    ru_news.cover_alt = "Сотрудники фонда на встрече с жителями"
    ru_news.save_revision().publish()

    article = Client().get("/ru/press/news/test-news/").content.decode()
    assert 'alt="Сотрудники фонда на встрече с жителями"' in article
    # В карточках ленты изображение декоративное: рядом заголовок-ссылка
    listing = Client().get("/ru/press/news/").content.decode()
    card_imgs = re.findall(r"<img[^>]*>", listing.split('class="news-card', 1)[1])
    assert card_imgs and all('alt=""' in tag for tag in card_imgs)
    assert "photo-0001" not in listing


def test_untranslated_page_links_to_notice_not_other_language(ru_news):
    html = Client().get("/ru/press/news/test-news/").content.decode()
    missing_url = f"/translation-missing/{ru_news.pk}/"
    assert missing_url in html
    # hreflang только для существующих переводов
    assert 'hreflang="uz-Latn" href="http://testserver/press/news/test-news/"' not in html

    response = Client().get(missing_url)
    assert response.status_code == 404
    body = response.content.decode()
    assert "Uşbu material tanlangan tilda hali eʼlon qilinmagan." in body
    assert "/ru/press/news/test-news/" in body
    assert "Текст новости." not in body  # текст на другом языке не подставляется
    assert 'name="robots" content="noindex"' in body


def test_translation_missing_redirects_when_translation_exists(site_tree):
    from news.models import NewsIndexPage

    ru_index = NewsIndexPage.objects.get(locale__language_code="ru", slug="news")
    response = Client().get(f"/en/translation-missing/{ru_index.pk}/")
    assert response.status_code == 302
    assert response["Location"] == "/en/press/news/"


def test_news_listing_is_per_language(ru_news):
    assert "Тестовая новость" in Client().get("/ru/press/news/").content.decode()
    assert "Тестовая новость" not in Client().get("/press/news/").content.decode()
    assert "Тестовая новость" in Client().get("/ru/").content.decode()
    assert "Тестовая новость" not in Client().get("/en/").content.decode()


def test_search_is_limited_to_current_language(ru_news):
    from wagtail.search.backends import get_search_backend

    get_search_backend().add(ru_news)
    ru = Client().get("/ru/search/", {"q": "Тестовая"}).content.decode()
    assert "/ru/press/news/test-news/" in ru
    en = Client().get("/en/search/", {"q": "Тестовая"}).content.decode()
    assert "/ru/press/news/test-news/" not in en


def test_search_page_is_noindex(site_tree):
    html = Client().get("/ru/search/").content.decode()
    assert 'name="robots" content="noindex"' in html


@pytest.mark.parametrize(
    "path",
    [
        "/debt-check/",
        "/uz-latn/debt-check/",
        "/ru/debt-check/",
        "/profile/",
        "/dashboard/",
        "/auth/myid/login/",
        "/auth/myid/callback/",
        "/guides/",
        "/leaders/",
        "/ru/api/profile/data/",
    ],
)
def test_legacy_financial_and_personal_routes_are_gone(site_tree, path):
    response = Client().get(path, follow=True)
    assert response.status_code == 404


@pytest.mark.parametrize("path", ["/uz/", "/uz/news/5/", "/kaa/", "/kaa/debt-check/"])
def test_old_language_prefixes_redirect_to_new_home(site_tree, path):
    response = Client().get(path)
    assert response.status_code == 301
    assert response["Location"] == "/"


def test_no_legacy_debt_models_or_settings():
    from django.apps import apps

    names = {m.__name__.lower() for m in apps.get_models()}
    assert "debt" not in names
    assert not any(name.startswith("MYID_") for name in dir(settings))


def test_security_headers_on_public_pages(site_tree):
    response = Client().get("/ru/")
    csp = response["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in response["Permissions-Policy"]
    assert response["X-Frame-Options"] == "SAMEORIGIN"


def test_admin_requires_login(site_tree):
    response = Client().get("/admin/")
    assert response.status_code == 302
    assert "/admin/login/" in response["Location"]
    assert "Content-Security-Policy" not in response


@pytest.fixture
def secret_admin_path():
    """Админка по адресу из DJANGO_ADMIN_PATH: URLconf пересобирается с другим путём."""
    from django.urls import clear_url_caches

    import config.urls

    prefix = "/k7f2-panel/"
    with override_settings(ADMIN_PATH="k7f2-panel", ADMIN_URL_PREFIX=prefix, CSP_EXEMPT_PREFIXES=[prefix]):
        importlib.reload(config.urls)
        clear_url_caches()
        yield prefix
    importlib.reload(config.urls)
    clear_url_caches()


def test_admin_moves_to_secret_path(site_tree, secret_admin_path):
    from django.utils import translation

    from core.middleware import SiteLocaleMiddleware

    response = Client().get(secret_admin_path)
    assert response.status_code == 302
    assert response["Location"].startswith(f"{secret_admin_path}login/")
    assert "Content-Security-Policy" not in response
    login = Client().get(f"{secret_admin_path}login/", HTTP_ACCEPT_LANGUAGE="ru")
    assert login.status_code == 200 and "Content-Security-Policy" not in login
    assert Client().get("/admin/").status_code == 404
    assert Client().get("/admin/login/").status_code == 404

    request = RequestFactory(HTTP_ACCEPT_LANGUAGE="ru").get(f"{secret_admin_path}login/")
    SiteLocaleMiddleware(lambda r: None).process_request(request)
    assert request.LANGUAGE_CODE == "ru"
    translation.deactivate()


def test_deploy_check_warns_about_default_admin_path():
    from core.checks import admin_path_check

    with override_settings(ADMIN_PATH="admin"):
        assert [w.id for w in admin_path_check(None)] == ["core.W001"]
    with override_settings(ADMIN_PATH="k7f2-panel"):
        assert admin_path_check(None) == []


def test_admin_path_is_validated(monkeypatch):
    from django.core.exceptions import ImproperlyConfigured

    import config.settings.base as base

    monkeypatch.setenv("DJANGO_ADMIN_PATH", "../etc")
    with pytest.raises(ImproperlyConfigured):
        importlib.reload(base)
    monkeypatch.setenv("DJANGO_ADMIN_PATH", "/abc-123/")
    importlib.reload(base)
    assert base.ADMIN_URL_PREFIX == "/abc-123/"
    monkeypatch.delenv("DJANGO_ADMIN_PATH")
    importlib.reload(base)


def test_robots_and_sitemap(site_tree):
    robots = Client().get("/robots.txt").content.decode()
    assert "admin" not in robots  # адрес админки не раскрываем
    assert "Sitemap: http://testserver/sitemap.xml" in robots
    sitemap = Client().get("/sitemap.xml")
    assert sitemap.status_code == 200
    content = sitemap.content.decode()
    for lang in LANGS:
        assert f"http://testserver{lang_url(lang)}press/news/" in content
    assert 'hreflang="uz-Cyrl" href="http://testserver/uz-cyrl/press/news/"' in content


def test_healthz():
    response = Client().get("/healthz/")
    assert response.status_code == 200
    assert response.content == b"ok"
    assert response["Cache-Control"] == "no-store"


@override_settings(ALLOWED_HOSTS=["reduction.uz"], SECURE_SSL_REDIRECT=True)
def test_healthz_works_for_container_healthcheck():
    """Healthcheck Docker обращается по 127.0.0.1 без HTTPS: не должно быть 400 или редиректа."""
    response = Client(HTTP_HOST="127.0.0.1:8000").get("/healthz/")
    assert response.status_code == 200
    # Для остальных адресов проверка Host продолжает действовать
    assert Client(HTTP_HOST="127.0.0.1:8000").get("/ru/").status_code == 400


def test_custom_404_is_localized(site_tree):
    response = Client().get("/ru/no-such-page/")
    assert response.status_code == 404
    assert "Страница не найдена" in response.content.decode()


def test_bootstrap_is_idempotent(site_tree):
    from django.core.management import call_command
    from wagtail.models import Page

    before = Page.objects.count()
    assert before == 1 + 4 + 7 * 4 + 37 * 4  # корень, главные, разделы и подразделы на 4 языках
    call_command("bootstrap_site", hostname="testserver", verbosity=0)
    assert Page.objects.count() == before


OFFICIAL_NAMES = {
    "uz-latn": "Özbekiston Respublikasi Kambağallikni qisqartiriş davlat maqsadli jamğarmasi",
    "uz-cyrl": "Ўзбекистон Республикаси Камбағалликни қисқартириш давлат мақсадли жамғармаси",
    "ru": "Государственный целевой фонд сокращения бедности Республики Узбекистан",
    "en": "State Targeted Fund for Poverty Reduction of the Republic of Uzbekistan",
}


@pytest.mark.parametrize("lang", OFFICIAL_NAMES)
def test_official_fund_name_on_every_language(site_tree, lang):
    html = Client().get(lang_url(lang)).content.decode()
    assert OFFICIAL_NAMES[lang] in html
    assert "фонд по сокращению бедности" not in html


def test_org_name_migration_keeps_custom_name(db):
    from django.apps import apps as django_apps

    from core.models import SiteSettings

    migration = importlib.import_module("core.migrations.0005_official_org_name")
    site_settings = SiteSettings.load()
    site_settings.org_name_ru = "Государственный целевой фонд по сокращению бедности"
    site_settings.org_name_en = "Custom name"
    site_settings.org_name_uz_latn = ""
    site_settings.save()
    migration.forwards(django_apps, None)
    site_settings.refresh_from_db()
    assert site_settings.org_name_ru == OFFICIAL_NAMES["ru"]
    assert site_settings.org_name_uz_latn == OFFICIAL_NAMES["uz-latn"]
    assert site_settings.org_name_en == "Custom name"


def test_telegram_bot_block_still_works_on_other_pages(site_tree):
    from wagtail.models import Locale

    from pages.models import StandardPage

    page = StandardPage.objects.get(locale=Locale.objects.get(language_code="ru"), slug="about")
    page.body = [("telegram_bot", None)]
    page.save_revision().publish()
    html = Client().get("/ru/fund/about/").content.decode()
    assert 'class="bot-card"' in html and 'class="anticor' not in html


def _footer(html):
    return html.partition('<footer class="site-footer">')[2]


def test_hotline_shown_only_when_it_differs_from_phone(site_tree):
    """Один и тот же номер в подвале и на странице контактов не повторяется строкой «Телефон доверия»."""
    from core.models import SiteSettings

    footer = _footer(Client().get("/ru/").content.decode())
    contacts = Client().get("/ru/contact/contacts/").content.decode()
    assert "Телефон: <a" in footer
    assert "Телефон доверия" not in footer
    assert "<dt>Телефон доверия</dt>" not in contacts
    site = SiteSettings.load()
    site.trust_phone = "+998 71 000 00 00"  # вымышленный номер
    site.save()
    footer = _footer(Client().get("/ru/").content.decode())
    contacts = Client().get("/ru/contact/contacts/").content.decode()
    assert "Телефон доверия: <a" in footer and "+998 71 000 00 00" in footer
    assert "<dt>Телефон доверия</dt>" in contacts


def test_footer_is_compact_and_separated(site_tree):
    html = Client().get("/ru/").content.decode()
    footer = _footer(html)
    assert 'class="site-footer__ribbon"' in footer  # граница между страницей и подвалом
    assert "При использовании материалов сайта ссылка на источник обязательна." in footer
    assert footer.count("Официальный веб-сайт") == 1


def test_section_menu_collapses_on_small_screens(site_tree):
    html = Client().get("/ru/fund/leadership/").content.decode()
    assert 'class="section-menu__full"' in html
    compact = html.partition('<details class="section-menu__compact">')[2].partition("</details>")[0]
    assert compact, "нет свёрнутого меню раздела"
    assert '<span class="section-menu__compact-current">Руководство</span>' in compact
    assert 'href="/ru/fund/"' in compact  # ссылка на сам раздел
    assert 'aria-current="page"' in compact


def test_home_tiles_are_not_customizable(site_tree):
    html = Client().get("/ru/").content.decode()
    assert 'class="quick-grid"' in html
    assert "quick-tiles.js" not in html
    assert "Настроить" not in html


def test_event_calendar_shows_dates_of_multi_day_event(site_tree):
    import datetime

    from django.utils import timezone
    from wagtail.models import Locale

    from news.models import EventIndexPage, EventPage

    index = EventIndexPage.objects.get(locale=Locale.objects.get(language_code="ru"), slug="events")
    start = timezone.localtime(timezone.now() + datetime.timedelta(days=3)).replace(hour=10, minute=0)
    one_day = EventPage(
        title="Тестовый семинар", slug="seminar", start=start, end=start.replace(hour=12), intro="Кратко."
    )
    several = EventPage(
        title="Тестовая выставка", slug="expo", start=start, end=start + datetime.timedelta(days=5), intro="Кратко."
    )
    for event in (one_day, several):
        index.add_child(instance=event)
        event.save_revision().publish()

    html = Client().get(index.url).content.decode()
    assert "10:00 – 12:00" in html
    # Многодневное событие: видна дата окончания, а не «10:00 – 10:00»
    assert "10:00 – 10:00" not in html
    end = start + datetime.timedelta(days=5)
    assert f"– {end.day} " in html


# ---------- Фирменный стиль (брендбук Фонда) ----------

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def test_brand_font_files_are_self_hosted_with_license():
    """Montserrat хранится на сайте (без внешних CDN) вместе с лицензией SIL OFL."""
    import re

    css = (STATIC_DIR / "css" / "site.css").read_text(encoding="utf-8")
    fonts = re.findall(r'url\("\.\./fonts/([^"]+)"\)', css)
    assert {"montserrat-latin.woff2", "montserrat-cyrillic.woff2", "montserrat-latin-ext.woff2"} <= set(fonts)
    for name in fonts:
        data = (STATIC_DIR / "fonts" / name).read_bytes()
        assert data[:4] == b"wOF2", name
    assert "SIL OPEN FONT LICENSE" in (STATIC_DIR / "fonts" / "OFL.txt").read_text(encoding="utf-8")
    # Стили не обращаются к внешним адресам (CSP: font-src 'self')
    assert not re.search(r"url\(\s*['\"]?(https?:)?//", css)


def test_brand_sprite_has_emblem_and_line_art():
    svg = (STATIC_DIR / "img" / "brand.svg").read_text(encoding="utf-8")
    assert '<symbol id="emblem"' in svg and '<symbol id="emblem-lines"' in svg
    assert "<script" not in svg.lower() and "href=" not in svg


@pytest.mark.parametrize(("lang", "cyrillic"), [("uz-latn", False), ("uz-cyrl", True), ("ru", True), ("en", False)])
def test_pages_use_brand_emblem_and_preload_font(site_tree, lang, cyrillic):
    html = Client().get(lang_url(lang, "fund/")).content.decode()
    # Векторная эмблема в шапке и подвале, линейный рисунок — в заголовке страницы
    assert html.count('href="/static/img/brand.svg#emblem"') == 2
    assert 'class="brand-art page-header__art"' in html
    assert 'aria-hidden="true"' in html
    # Шрифт с нужным набором букв загружается заранее
    assert 'href="/static/fonts/montserrat-latin.woff2" as="font" type="font/woff2" crossorigin' in html
    assert ('montserrat-cyrillic.woff2" as="font"' in html) is cyrillic


def test_home_hero_uses_line_art(site_tree):
    html = Client().get(lang_url("ru")).content.decode()
    assert 'class="brand-art hero__art"' in html
    assert "emblem-white.png" not in html and "logo-96.png" not in html


# ---------------------------------------------------------------- некорректные и подделанные адреса


@pytest.mark.parametrize(
    "path",
    [
        "/uz-latn//example.org/",
        "/uz-latn///example.org/",
        "/uz-latn/%2Fexample.org/login",
        "/uz-latn/%2F%2Fexample.org",
        "/uz-latn/%5Cexample.org/",
        "/uz-latn/%5C%5Cexample.org/",
        "/UZ-LATN//example.org/?next=//example.org",
    ],
)
def test_language_redirect_stays_on_this_site(site_tree, path):
    response = Client().get(path)
    location = response.headers.get("Location", "")
    assert response.status_code == 301
    assert location.startswith("/") and not location.startswith(("//", "/\\"))
    assert urlsplit(urljoin("https://testserver/", location)).hostname == "testserver"


@pytest.mark.parametrize(
    "path", ["//example.org/", "//example.org", "/ru//example.org", "/%2Fexample.org", "/en/%5Cexample.org"]
)
def test_other_addresses_never_redirect_outside(site_tree, path):
    location = Client().get(path).headers.get("Location", "")
    assert urlsplit(urljoin("https://testserver/", location)).hostname == "testserver"


def test_language_redirect_keeps_special_characters(site_tree):
    response = Client().get("/uz-latn/fund/a%3Fb%23c/?q=%D1%84%D0%BE%D0%BD%D0%B4&page=2")
    assert response.headers["Location"] == "/fund/a%3Fb%23c/?q=%D1%84%D0%BE%D0%BD%D0%B4&page=2"


@pytest.mark.parametrize(
    "path",
    [
        "/search/?q=%00",
        "/search/?q=fond%00",
        "/ru/search/?q=a&x=%00",
        "/ru/news/?category=%00",
        "/ru/documents/legislation/?category=a%00b",
        "/ru/%00/",
        "/%00",
        "/documents/1/%00.pdf",
    ],
)
def test_null_byte_in_address_is_a_bad_request(site_tree, path):
    response = Client(raise_request_exception=False).get(path)
    assert response.status_code == 400
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_encoded_percent_sign_is_still_allowed(site_tree):
    """%2500 — это текст «%00», а не нулевой байт: такой поиск допустим."""
    assert Client().get("/search/?q=%2500").status_code == 200


def test_null_byte_in_login_form_is_rejected(site_tree):
    response = Client(raise_request_exception=False).post(
        reverse("wagtailadmin_login"), {"username": "a\x00b", "password": "x\x00y"}
    )
    assert response.status_code == 200 and not response.wsgi_request.user.is_authenticated


@pytest.mark.parametrize("year", ["0000", "²²²²", "٢٠٢٤", "20 4", "-202", "99999", "abcd", ""])
def test_wrong_year_in_documents_is_ignored(site_tree, year):
    from documents.models import DocumentIndexPage

    index = DocumentIndexPage.objects.live().filter(locale__language_code="ru").first()
    response = Client(raise_request_exception=False).get(index.url, {"year": year})
    assert response.status_code == 200 and response.context["active_year"] == ""


def test_year_filter_still_works(site_tree):
    from documents.models import DocumentIndexPage, DocumentPage

    index = DocumentIndexPage.objects.live().filter(locale__language_code="ru").first()
    for year in (2024, 2025):
        index.add_child(instance=DocumentPage(title=f"Документ {year}", slug=f"doc-{year}", doc_date=f"{year}-05-01"))
    response = Client().get(index.url, {"year": "2024"})
    assert [d.title for d in response.context["documents_page"]] == ["Документ 2024"]
    assert response.context["active_year"] == "2024"
