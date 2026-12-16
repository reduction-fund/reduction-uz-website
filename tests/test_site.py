import pytest
from django.conf import settings
from django.test import Client, override_settings

LANGS = ["uz-latn", "uz-cyrl", "ru", "en"]

pytestmark = pytest.mark.django_db


def test_root_redirects_to_default_language(site_tree):
    response = Client().get("/")
    assert response.status_code == 302
    assert response["Location"] == "/uz-latn/"


def test_root_respects_accept_language(site_tree):
    response = Client(HTTP_ACCEPT_LANGUAGE="ru").get("/")
    assert response["Location"] == "/ru/"


@pytest.mark.parametrize("lang", LANGS)
def test_home_page_in_each_language(site_tree, lang):
    response = Client().get(f"/{lang}/")
    assert response.status_code == 200
    html = response.content.decode()
    hreflang = {"uz-latn": "uz-Latn", "uz-cyrl": "uz-Cyrl", "ru": "ru", "en": "en"}[lang]
    assert f'<html lang="{hreflang}">' in html
    # Переключатель содержит все четыре языка
    for label in ("Oʻzbekcha", "Ўзбекча", "Русский", "English"):
        assert label in html


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("section", ["news", "documents", "contacts"])
def test_base_sections_exist_in_each_language(site_tree, lang, section):
    assert Client().get(f"/{lang}/{section}/").status_code == 200


def test_interface_is_translated(site_tree):
    html = Client().get("/uz-cyrl/").content.decode()
    assert "Расмий веб-сайт" in html
    assert "Official website" not in html
    html = Client().get("/uz-latn/").content.decode()
    assert "Rasmiy veb-sayt" in html


def test_hreflang_alternates_on_home(site_tree):
    html = Client().get("/ru/").content.decode()
    for code in ("uz-Latn", "uz-Cyrl", "ru", "en", "x-default"):
        assert f'hreflang="{code}" href="http://testserver/' in html
    assert '<link rel="canonical" href="http://testserver/ru/">' in html


def test_news_page_renders(ru_news):
    response = Client().get("/ru/news/test-news/")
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

    article = Client().get("/ru/news/test-news/").content.decode()
    assert 'alt="Сотрудники фонда на встрече с жителями"' in article
    # В карточках ленты изображение декоративное: рядом заголовок-ссылка
    listing = Client().get("/ru/news/").content.decode()
    card_imgs = re.findall(r"<img[^>]*>", listing.split('class="news-card', 1)[1])
    assert card_imgs and all('alt=""' in tag for tag in card_imgs)
    assert "photo-0001" not in listing


def test_untranslated_page_links_to_notice_not_other_language(ru_news):
    html = Client().get("/ru/news/test-news/").content.decode()
    missing_url = f"/uz-latn/translation-missing/{ru_news.pk}/"
    assert missing_url in html
    # hreflang только для существующих переводов
    assert 'hreflang="uz-Latn" href="http://testserver/uz-latn/news/test-news/"' not in html

    response = Client().get(missing_url)
    assert response.status_code == 404
    body = response.content.decode()
    assert "Ushbu material tanlangan tilda hali eʼlon qilinmagan." in body
    assert "/ru/news/test-news/" in body
    assert "Текст новости." not in body  # текст на другом языке не подставляется
    assert 'name="robots" content="noindex"' in body


def test_translation_missing_redirects_when_translation_exists(site_tree):
    from news.models import NewsIndexPage

    ru_index = NewsIndexPage.objects.get(locale__language_code="ru")
    response = Client().get(f"/en/translation-missing/{ru_index.pk}/")
    assert response.status_code == 302
    assert response["Location"] == "/en/news/"


def test_news_listing_is_per_language(ru_news):
    assert "Тестовая новость" in Client().get("/ru/news/").content.decode()
    assert "Тестовая новость" not in Client().get("/uz-latn/news/").content.decode()
    assert "Тестовая новость" in Client().get("/ru/").content.decode()
    assert "Тестовая новость" not in Client().get("/en/").content.decode()


def test_search_is_limited_to_current_language(ru_news):
    from wagtail.search.backends import get_search_backend

    get_search_backend().add(ru_news)
    ru = Client().get("/ru/search/", {"q": "Тестовая"}).content.decode()
    assert "/ru/news/test-news/" in ru
    en = Client().get("/en/search/", {"q": "Тестовая"}).content.decode()
    assert "/ru/news/test-news/" not in en


def test_search_page_is_noindex(site_tree):
    html = Client().get("/ru/search/").content.decode()
    assert 'name="robots" content="noindex"' in html


@pytest.mark.parametrize(
    "path",
    [
        "/uz-latn/debt-check/",
        "/ru/debt-check/",
        "/uz-latn/profile/",
        "/uz-latn/dashboard/",
        "/auth/myid/login/",
        "/auth/myid/callback/",
        "/uz-latn/guides/",
        "/uz-latn/leaders/",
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
    assert response["Location"] == "/uz-latn/"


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


def test_robots_and_sitemap(site_tree):
    robots = Client().get("/robots.txt").content.decode()
    assert "Disallow: /admin/" in robots
    assert "Sitemap: http://testserver/sitemap.xml" in robots
    sitemap = Client().get("/sitemap.xml")
    assert sitemap.status_code == 200
    content = sitemap.content.decode()
    for lang in LANGS:
        assert f"http://testserver/{lang}/news/" in content
    assert 'hreflang="uz-Cyrl" href="http://testserver/uz-cyrl/news/"' in content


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
    call_command("bootstrap_site", hostname="testserver", verbosity=0)
    assert Page.objects.count() == before
