"""Интерактивная карта регионов на странице «Региональные представители»."""

import importlib
import re

import pytest
from django.apps import apps as django_apps
from django.core.management import call_command
from django.test import Client
from django.utils import translation

from core.govuz import find_page, load
from pages.regions import BY_CODE, LABELS, REGIONS, build_region_map, guess_region
from pages.uzmap import CENTERS, SHAPES, VIEWBOX

PATH_RE = re.compile(r"(M-?[\d.]+ -?[\d.]+(l-?[\d.]+ -?[\d.]+)+z)+")
LANG_PREFIX = {"uz-latn": "", "uz-cyrl": "/uz-cyrl", "ru": "/ru", "en": "/en"}


def test_regions_cover_all_14_with_names_and_shapes():
    assert len(REGIONS) == 14
    assert set(BY_CODE) == set(SHAPES) == set(CENTERS)
    _, _, width, height = map(float, VIEWBOX.split())
    for region in REGIONS:
        assert set(region.names) == set(region.short) == {"uz-latn", "uz-cyrl", "ru", "en"}
        assert all(region.names.values()) and all(region.short.values())
        assert PATH_RE.fullmatch(SHAPES[region.code]), region.code
        x, y = LABELS.get(region.code) or CENTERS[region.code]
        assert 0 < x < width and 0 < y < height, region.code
    # Узбекская латиница — в новой орфографии
    uz = " ".join(region.names["uz-latn"] for region in REGIONS)
    assert "Qoraqalpoğiston" in uz and "Farğona" in uz and "Toşkent şahri" in uz
    assert "'" not in uz and "‘" not in uz


def test_guess_region_from_department_names_in_all_languages():
    people = load("people.json")
    for lang, rows in people["fund/regional-representatives"]["people"].items():
        codes = [guess_region(row["group"], row["position"]) for row in rows]
        assert sorted(codes) == sorted(BY_CODE), lang
    for path in ("fund/leadership", "fund/central-office"):
        for rows in people[path]["people"].values():
            assert not any(guess_region(row["group"], row["position"]) for row in rows), path
    # Город и область Ташкент не путаются; старое написание тоже понимается
    assert guess_region("Управление по городу Ташкент") == "tashkent-city"
    assert guess_region("Управление по Ташкентской области") == "tashkent-region"
    assert guess_region("Toshkent shahar boshqarmasi") == "tashkent-city"
    assert guess_region("Farg‘ona viloyati") == "fergana"
    assert guess_region("Отдел кадров", "") == ""


def test_build_region_map_needs_regions():
    class P:
        def __init__(self, pk, region):
            self.pk, self.region = pk, region

    assert build_region_map([P(1, ""), P(2, "")], "ru") is None
    data = build_region_map([P(7, "andijan"), P(8, "andijan"), P(9, "")], "en")
    assert data["viewbox"] == VIEWBOX and len(data["regions"]) == 14
    andijan = next(item for item in data["regions"] if item["code"] == "andijan")
    assert andijan["name"] == "Andijan Region" and andijan["anchor"] == "person-7"
    assert [p.pk for p in andijan["people"]] == [7, 8]
    assert [item["code"] for item in data["options"]] == ["andijan"]


@pytest.fixture
def imported(site_tree):
    call_command("import_govuz", "--once", verbosity=0)
    return site_tree


@pytest.mark.django_db
def test_import_sets_regions_only_for_regional_representatives(imported):
    for lang, home in imported.items():
        regional = find_page(home, "fund/regional-representatives")
        assert sorted(regional.people.values_list("region", flat=True)) == sorted(BY_CODE), lang
        # Версия страницы (её открывает редактор CMS) тоже знает регионы
        draft = regional.get_latest_revision_as_object()
        assert sorted(p.region for p in draft.people.all()) == sorted(BY_CODE), lang
        for path in ("fund/leadership", "fund/central-office"):
            assert not find_page(home, path).people.exclude(region="").exists()


@pytest.mark.django_db
@pytest.mark.parametrize("lang", ["uz-latn", "uz-cyrl", "ru", "en"])
def test_regional_page_renders_map(imported, lang):
    html = Client().get(f"{LANG_PREFIX[lang]}/fund/regional-representatives/").content.decode()
    assert html.count("data-region-map") == 1
    assert len(re.findall(r'<a class="region" href="#person-\d+" data-region="', html)) == 14
    assert html.count('class="person-card" id="person-') == 14
    assert html.count("data-region=") == 14 + 14  # регион на карте + карточка в списке
    assert "js/region-map" in html
    with translation.override(lang):
        title = translation.gettext("Find the representative in your region")
    assert title in html
    andijan = BY_CODE["andijan"]
    assert andijan.name(lang) in html and andijan.short_name(lang) in html
    # Координаты без локализации (в русской версии не должно быть «470,0»)
    assert re.search(r'data-x="\d+\.\d+"', html) and not re.search(r'data-x="\d+,\d+"', html)
    # CSP: в блоке карты нет встроенных стилей и скриптов
    block = html[html.index('<section class="region-map"') : html.index("</section>", html.index("data-region-map"))]
    assert "style=" not in block and "<script" not in block and "onclick" not in block


@pytest.mark.django_db
def test_other_staff_pages_have_no_map(imported):
    for path in ("/ru/fund/leadership/", "/ru/fund/central-office/"):
        html = Client().get(path).content.decode()
        assert "data-region-map" not in html and "region-map.js" not in html


@pytest.mark.django_db
def test_data_migration_fills_people_and_revisions(imported):
    from pages.models import Person

    regional = find_page(imported["ru"], "fund/regional-representatives")
    leaders = find_page(imported["ru"], "fund/leadership")
    # Состояние «до миграции»: регионов нет ни в сотрудниках, ни в версии страницы
    Person.objects.update(region="")
    revision = regional.latest_revision
    for row in revision.content["people"]:
        row.pop("region", None)
    revision.save(update_fields=["content"])
    regional.people.filter(sort_order=0).update(region="namangan")  # указанный вручную — не трогаем

    migration = importlib.import_module("pages.migrations.0006_fill_person_region")
    migration.fill(django_apps, None)

    regions = dict(regional.people.values_list("sort_order", "region"))
    assert regions[0] == "namangan"
    assert len({code for order, code in regions.items() if order}) == 13
    assert not leaders.people.exclude(region="").exists()
    revision.refresh_from_db()
    assert all(row.get("region") for row in revision.content["people"])
