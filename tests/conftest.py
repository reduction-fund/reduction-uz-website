import pytest
from django.core.management import call_command


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """Структура сайта (языки, главные страницы, 7 разделов с подразделами)
    и ответы помощника создаются один раз.

    Каждый тест работает в транзакции, которая откатывается, поэтому изменения
    одного теста не видны другим.
    """
    with django_db_blocker.unblock():
        call_command("bootstrap_site", hostname="testserver", port=80, verbosity=0)
        call_command("load_assistant", verbosity=0)


@pytest.fixture
def site_tree(db):
    """Главные страницы на четырёх языках (структура уже создана в django_db_setup)."""
    from django.core.cache import cache

    from home.models import HomePage

    cache.clear()  # кэш адресов сайтов Wagtail не должен переживать тест
    return {p.locale.language_code: p for p in HomePage.objects.select_related("locale")}


@pytest.fixture
def ru_news(site_tree):
    from django.utils import timezone
    from wagtail.models import Locale

    from news.models import NewsIndexPage, NewsPage

    index = NewsIndexPage.objects.get(locale=Locale.objects.get(language_code="ru"), slug="news")
    page = NewsPage(
        title="Тестовая новость о работе фонда",
        slug="test-news",
        intro="Краткое содержание тестовой новости.",
        date=timezone.now(),
        body=[("paragraph", "<p>Текст новости.</p>")],
    )
    index.add_child(instance=page)
    page.save_revision().publish()
    return page
