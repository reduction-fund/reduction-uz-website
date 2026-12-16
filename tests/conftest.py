import pytest
from django.core.management import call_command


@pytest.fixture
def site_tree(db):
    """Языки, главные страницы и базовые разделы на четырёх языках."""
    call_command("bootstrap_site", hostname="testserver", port=80, verbosity=0)
    from home.models import HomePage

    return {p.locale.language_code: p for p in HomePage.objects.select_related("locale")}


@pytest.fixture
def ru_news(site_tree):
    from django.utils import timezone
    from wagtail.models import Locale

    from news.models import NewsIndexPage, NewsPage

    index = NewsIndexPage.objects.get(locale=Locale.objects.get(language_code="ru"))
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
