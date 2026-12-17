"""Узбекская латиница с буквами Ö, Ğ, Ş, Ç: конвертер, переводы, бот, команда и поиск."""

from pathlib import Path

import polib
import pytest
from django.core.management import call_command
from django.test import Client

from antikor import texts
from core.uzlatin import needs_conversion, to_new_latin


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Oʻzbekcha", "Özbekça"),
        ("OʻZBEKISTON", "ÖZBEKISTON"),
        ("Toshkent shahri, Qoratosh koʻchasi", "Toşkent şahri, Qoratoş köçasi"),
        ("Chorshanba, SHANBA", "Çorşanba, ŞANBA"),
        ("Kambagʻallikni qisqartirish jamg‘armasi", "Kambağallikni qisqartiriş jamğarmasi"),
        ("to'g'ri", "töğri"),  # апостроф перед буквой — это ʻ
        ("'Radio' va 'Salo'", "'Radio' va 'Salo'"),  # а здесь — кавычки
        ("Is'hoq", "Is'hoq"),  # s'h — два звука, не Ş
        ("maʼlumot", "maʼlumot"),  # тутуқ белгиси остаётся
        ("F. I. Sh.", "F. I. Ş."),
    ],
)
def test_converter(old, new):
    assert to_new_latin(old) == new
    assert to_new_latin(new) == new  # повторное применение ничего не меняет


@pytest.mark.parametrize(
    "text",
    [
        "https://t.me/Jamgarma_antikor_bot",
        "@shahar_bot",
        "info@reduction.uz",
        "/start",
        "%(counter)s",
        "{shahar}",
        '<a href="/ru/search/?q=shahar" class="chip">',
        "reduction.uz/shahar",
    ],
)
def test_converter_keeps_technical_fragments(text):
    assert to_new_latin(f"shahar {text} shahar") == f"şahar {text} şahar"


def test_uzbek_latin_translations_use_new_letters():
    po = polib.pofile(str(Path(__file__).resolve().parent.parent / "locale/uz_Latn/LC_MESSAGES/django.po"))
    old = [e.msgid for e in po if needs_conversion(e.msgstr) or any(map(needs_conversion, e.msgstr_plural.values()))]
    assert not old, f"Переведите в буквы Ö, Ğ, Ş, Ç: {old}"


def test_bot_texts_use_new_letters():
    for key, value in texts.TEXTS["uz-latn"].items():
        assert not needs_conversion(value), key
    for _code, names in texts.REGIONS:
        assert not any(map(needs_conversion, names["uz-latn"]))
    assert texts.language_label("uz-latn").startswith("Özbekça")


@pytest.mark.django_db
def test_convert_command_updates_old_content(site_tree):
    from wagtail.models import Locale

    from news.models import NewsCategory
    from pages.models import StandardPage

    parent = StandardPage.objects.get(locale=Locale.objects.get(language_code="uz-latn"), slug="about")
    page = StandardPage(
        title="Toshkent shahri boʻyicha",
        slug="toshkent-shahri",
        intro="Qoʻshimcha maʼlumot",
        body=[
            ("paragraph", '<p>Biz bilan <a href="https://t.me/shahar_bot">bogʻlaning</a>.</p>'),
            ("notice", {"style": "info", "text": "<p>Diqqat: shanba</p>"}),
        ],
    )
    parent.add_child(instance=page)
    page.save_revision().publish()
    ru_page = StandardPage.objects.get(locale=Locale.objects.get(language_code="ru"), slug="about")
    ru_title = ru_page.title
    category = NewsCategory.objects.create(slug="choralar", name_uz_latn="Choralar", name_ru="Меры")

    call_command("convert_uz_latin", "--dry-run", verbosity=0, stdout=open("/dev/null", "w"))  # noqa: SIM115
    page.refresh_from_db()
    assert page.title == "Toshkent shahri boʻyicha"  # --dry-run ничего не сохраняет

    call_command("convert_uz_latin", verbosity=0, stdout=open("/dev/null", "w"))  # noqa: SIM115
    page.refresh_from_db()
    assert page.title == "Toşkent şahri böyiça"
    assert page.slug == "toshkent-shahri"  # адрес не меняется
    assert page.intro == "Qöşimça maʼlumot"
    html = str(page.body)
    assert "boğlaning" in html and "https://t.me/shahar_bot" in html and "şanba" in html
    draft = page.get_latest_revision_as_object()
    assert draft.title == "Toşkent şahri böyiça"  # редакция в админке — тоже новыми буквами
    category.refresh_from_db()
    assert (category.name_uz_latn, category.name_ru) == ("Çoralar", "Меры")
    ru_page.refresh_from_db()
    assert ru_page.title == ru_title  # другие языки не трогаются

    response = Client().get(page.url)
    assert "Toşkent şahri böyiça" in response.content.decode()


@pytest.mark.django_db
def test_search_understands_old_spelling(site_tree):
    from wagtail.models import Locale
    from wagtail.search.backends import get_search_backend

    from pages.models import StandardPage

    parent = StandardPage.objects.get(locale=Locale.objects.get(language_code="uz-latn"), slug="about")
    page = StandardPage(title="Qoratoş köçasi", slug="qoratosh", intro="Toşkent şahri")
    parent.add_child(instance=page)
    get_search_backend().add(page)
    html = Client().get("/uz-latn/search/", {"q": "Qoratosh"}).content.decode()
    assert page.url in html
    assert 'value="Qoratosh"' in html  # в поле поиска остаётся то, что ввёл посетитель
