"""Кэш готовых страниц для анонимных посетителей и предзагрузка по наведению."""

import json
from unittest import mock

import pytest
from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from core import pagecache

pytestmark = pytest.mark.django_db

cached = override_settings(PAGE_CACHE_SECONDS=60)


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


@cached
def test_second_visit_is_served_from_cache_with_all_headers(site_tree):
    client = Client()
    first = client.get("/ru/")
    assert first.status_code == 200 and first["X-Cache"] == "MISS"
    second = client.get("/ru/")
    assert second.status_code == 200 and second["X-Cache"] == "HIT"
    assert second.content == first.content
    # Заголовки безопасности добавляются и к сохранённой копии
    assert "script-src 'self'" in second["Content-Security-Policy"]
    assert second["X-Frame-Options"] == "SAMEORIGIN"
    assert second["Content-Language"] == "ru"
    assert second["Content-Type"].startswith("text/html")
    assert second["Speculation-Rules"] == '"/speculation-rules.json"'
    assert not second.cookies


@cached
def test_languages_and_pages_are_cached_separately(site_tree):
    client = Client()
    client.get("/")
    client.get("/ru/")
    uz = client.get("/")
    ru = client.get("/ru/")
    assert uz["X-Cache"] == ru["X-Cache"] == "HIT"
    assert uz["Content-Language"] == "uz-latn" and ru["Content-Language"] == "ru"
    assert uz.content != ru.content


@cached
def test_publishing_a_page_refreshes_cached_pages(site_tree, django_capture_on_commit_callbacks):
    from wagtail.models import Locale

    from news.models import NewsIndexPage, NewsPage

    index = NewsIndexPage.objects.get(locale=Locale.objects.get(language_code="ru"), slug="news")
    client = Client()
    client.get(index.url)
    assert client.get(index.url)["X-Cache"] == "HIT"

    with django_capture_on_commit_callbacks(execute=True):
        page = NewsPage(title="Свежая тестовая запись", slug="fresh", intro="Кратко.", date=timezone.now())
        index.add_child(instance=page)
        page.save_revision().publish()

    response = client.get(index.url)
    assert response["X-Cache"] == "MISS"
    assert "Свежая тестовая запись" in response.content.decode()

    with django_capture_on_commit_callbacks(execute=True):
        page.unpublish()
    response = client.get(index.url)
    assert response["X-Cache"] == "MISS"
    assert "Свежая тестовая запись" not in response.content.decode()


@cached
def test_site_settings_change_refreshes_cached_pages(site_tree, django_capture_on_commit_callbacks):
    from core.models import SiteSettings

    client = Client()
    client.get("/ru/")
    with django_capture_on_commit_callbacks(execute=True):
        site_settings = SiteSettings.load()
        site_settings.working_hours_ru = "Тестовый график: пн–пт"
        site_settings.save()
    response = client.get("/ru/")
    assert response["X-Cache"] == "MISS"


@cached
def test_change_is_not_visible_before_commit(site_tree, django_capture_on_commit_callbacks):
    """Версия меняется только после фиксации транзакции."""
    version = pagecache.current_version()
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        pagecache.schedule_bump()
    assert pagecache.current_version() == version
    for callback in callbacks:
        callback()
    assert pagecache.current_version() != version


@cached
def test_staff_and_visitors_with_session_bypass_cache(site_tree, django_user_model):
    Client().get("/ru/")  # сохранённая копия для анонимных посетителей

    with_session = Client()
    with_session.cookies[settings.SESSION_COOKIE_NAME] = "something"
    assert "X-Cache" not in with_session.get("/ru/")

    editor = Client()
    editor.force_login(django_user_model.objects.create_user("editor", "editor@example.com", "x"))
    assert "X-Cache" not in editor.get("/ru/")


@cached
@pytest.mark.parametrize(
    "path",
    [
        "/ru/search/?q=fond",
        "/search/?q=fond",
        "/ru/?utm_source=test",
        "/ru/press/news/?page=1&page=2",
        "/ru/press/news/?page=%3Cscript%3E",
        "/ru/no-such-page/",
        "/robots.txt",
        "/sitemap.xml",
    ],
)
def test_not_cached(site_tree, path):
    client = Client()
    client.get(path)
    assert "X-Cache" not in client.get(path)


@cached
def test_allowed_filters_are_cached_per_value(site_tree):
    client = Client()
    assert client.get("/ru/press/news/?page=2")["X-Cache"] == "MISS"
    assert client.get("/ru/press/news/?page=2")["X-Cache"] == "HIT"
    assert client.get("/ru/press/news/")["X-Cache"] == "MISS"


@cached
def test_password_protected_page_is_never_cached(site_tree):
    from wagtail.models import Page, PageViewRestriction

    page = Page.objects.get(locale__language_code="ru", slug="fund").specific
    PageViewRestriction.objects.create(page=page, restriction_type=PageViewRestriction.PASSWORD, password="test-only")
    client = Client()
    client.cookies[settings.CSRF_COOKIE_NAME] = "a" * 32
    for _ in range(2):
        response = client.get(page.url)
        assert "X-Cache" not in response


@cached
def test_broken_cache_does_not_break_the_site(site_tree):
    with mock.patch("core.pagecache.cache") as broken:
        broken.get.side_effect = RuntimeError("cache down")
        response = Client().get("/ru/")
    assert response.status_code == 200 and "X-Cache" not in response

    with mock.patch("core.pagecache.cache") as broken:
        broken.get.return_value = None
        broken.set.side_effect = RuntimeError("cache down")
        response = Client().get("/ru/")
    assert response.status_code == 200 and "X-Cache" not in response

    with mock.patch("core.pagecache.cache") as broken:
        broken.set.side_effect = RuntimeError("cache down")
        pagecache.bump_version()  # сбой сброса не мешает публикации


@cached
def test_lost_version_key_never_reuses_old_entries(site_tree):
    client = Client()
    client.get("/ru/")
    cache.delete(pagecache.VERSION_KEY)
    assert client.get("/ru/")["X-Cache"] == "MISS"


@cached
def test_clear_page_cache_command(site_tree):
    client = Client()
    client.get("/ru/")
    call_command("clear_page_cache", verbosity=0)
    assert client.get("/ru/")["X-Cache"] == "MISS"


def test_cache_is_off_when_seconds_is_zero(site_tree):
    client = Client()
    client.get("/ru/")
    assert "X-Cache" not in client.get("/ru/")


def test_speculation_rules(site_tree):
    response = Client().get("/speculation-rules.json")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/speculationrules+json"
    rules = json.loads(response.content)
    rule = rules["prerender"][0]
    assert rule["eagerness"] == "moderate"
    excluded = json.dumps(rule["where"])
    for prefix in ("/documents/*", "/media/*", "/search/*", "[target=_blank]"):
        assert prefix in excluded
    # Адрес админки в правилах не раскрывается
    assert settings.ADMIN_PATH not in excluded

    assert Client().get("/ru/")["Speculation-Rules"] == '"/speculation-rules.json"'
    assert "Speculation-Rules" not in Client().get("/admin/login/")
