"""Перенос постоянных разделов с gov.uz/mj: данные, команда import_govuz и новые блоки."""

import json

import pytest
from django.core.management import call_command
from django.test import Client

from core.govuz import CONTENT_DIR, LANGS, load
from core.templatetags.site_tags import glossary_groups, grid_table, tel_href


def _strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def test_content_files_are_complete():
    pages = load("pages.json")
    assert len(pages) == 21
    for path, entry in pages.items():
        langs = set(LANGS) if not entry.get("only_uz_latn") else {"uz-latn"}
        assert set(entry["body"]) == langs, path
        assert all(entry["body"][lang] for lang in langs), path
    people = load("people.json")
    assert {k: len(v["people"]["ru"]) for k, v in people.items()} == {
        "fund/leadership": 2,
        "fund/central-office": 9,
        "fund/regional-representatives": 14,
    }
    for entry in people.values():
        for rows in entry["people"].values():
            for row in rows:
                assert row["full_name"] and row["position"]
                assert not row["photo"] or (CONTENT_DIR / row["photo"]).is_file()


def test_content_uses_new_uzbek_latin_letters():
    """Узбекская латиница — в новой орфографии (ş, ç, ğ, ö), без апострофов o‘/g‘."""
    text = " ".join(_strings(load("pages.json")["fund/about"]["body"]["uz-latn"]))
    assert "Jamğarma" in text
    assert "Jamg‘arma" not in text and "Jamg'arma" not in text


@pytest.fixture
def imported(site_tree):
    call_command("import_govuz", "--once", verbosity=0)
    return site_tree


def _page(home, path):
    from core.govuz import find_page

    return find_page(home, path)


@pytest.mark.django_db
def test_import_fills_pages_people_and_settings(imported):
    from core.models import ContentImport, SiteSettings

    for lang, home in imported.items():
        about = _page(home, "fund/about")
        assert len(about.body) > 0, lang
        assert about.live and not about.has_unpublished_changes
        regional = _page(home, "fund/regional-representatives")
        assert regional.people.count() == 14
        assert regional.people.filter(photo__isnull=False).count() == 14
        leaders = _page(home, "fund/leadership")
        assert leaders.layout == "leaders" and leaders.people.count() == 2
        reports = _page(home, "documents/reports")
        assert [block.block_type for block in reports.body] == ["data_table", "data_table"]
    ru = imported["ru"]
    assert _page(ru, "fund/leadership").people.first().full_name == "Давлатов Алишер Сапарович"
    assert ContentImport.objects.filter(name="govuz-mj-permanent-sections").count() == 1
    site = SiteSettings.load()
    assert site.email and site.address_ru


@pytest.mark.django_db
def test_import_is_idempotent_and_keeps_edited_content(imported):
    from pages.models import Person

    about = _page(imported["ru"], "fund/about")
    about.body = [("paragraph", "<p>Текст редактора</p>")]
    about.save_revision().publish()
    people_before = Person.objects.count()

    call_command("import_govuz", "--once", verbosity=0)  # отметка есть — ничего не делает
    call_command("import_govuz", verbosity=0)  # без отметки — только пустое, а пустого нет

    about = _page(imported["ru"], "fund/about")
    assert about.body[0].value.source == "<p>Текст редактора</p>"
    assert Person.objects.count() == people_before


@pytest.mark.django_db
def test_uzbek_only_pages_get_notice(imported):
    page = _page(imported["ru"], "digital/open-data")
    assert page.body[0].block_type == "notice"
    assert "только на узбекском" in page.body[0].value["text"].source


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("lang", "path", "expected"),
    [
        ("ru", "fund/leadership", "Давлатов Алишер Сапарович"),
        ("ru", "fund/regional-representatives", "Управление по Андижанской области"),
        ("ru", "fund/structure", "Исполнительный директор"),
        ("ru", "services/loan", "Форма выделения средств"),
        ("ru", "activity/partners", "Официальный веб-сайт"),
        ("ru", "documents/legislation", "lex.uz/docs/-7428395"),
        ("ru", "documents/reports", "млн сум"),
        ("ru", "press/glossary", "Алфавитный указатель"),
        ("ru", "contact/bank-details", "312018523"),
        ("en", "press/faq", "Who can receive financial assistance"),
        ("uz-cyrl", "fund/structure", "штат бирлиги"),
        ("uz-latn", "fund/about", "Jamğarma"),
    ],
)
def test_imported_pages_render(imported, lang, path, expected):
    prefix = "" if lang == "uz-latn" else f"/{lang}"
    response = Client().get(f"{prefix}/{path}/")
    assert response.status_code == 200
    assert expected in response.content.decode()


def test_grid_table_merges_cells_and_marks_numbers():
    grid = grid_table(
        {
            "data": [["№", "Показатель", "План", ""], ["", "", "год", "квартал"], ["1", "Доходы", "5 816,2", "12"]],
            "mergeCells": [
                {"row": 0, "col": 0, "rowspan": 2, "colspan": 1},
                {"row": 0, "col": 1, "rowspan": 2, "colspan": 1},
                {"row": 0, "col": 2, "rowspan": 1, "colspan": 2},
            ],
            "cell": [],
        },
        2,
    )
    assert [len(row) for row in grid["head"]] == [3, 2]
    assert grid["head"][0][2]["colspan"] == 2
    assert [cell["numeric"] for cell in grid["body"][0]] == [False, False, True, True]


def test_tel_href_drops_extension():
    assert tel_href("+998 71 238 69 00 (3359)") == "+998712386900"
    assert tel_href("+998 94 909 70 77") == "+998949097077"


def test_glossary_groups_sorted_by_letter():
    groups = glossary_groups([{"term": "Субсидия"}, {"term": "«Махалля»"}, {"term": "Грант"}, {"term": "Ссуда"}])
    assert [g["letter"] for g in groups] == ["Г", "М", "С"]
    assert [i["term"] for i in groups[2]["items"]] == ["Ссуда", "Субсидия"]


def test_people_data_has_no_mixed_scripts():
    """Нет латинских букв-двойников внутри кириллических слов (опечатки исходника исправлены)."""
    import re

    people = json.loads((CONTENT_DIR / "people.json").read_text(encoding="utf-8"))
    for entry in people.values():
        for lang in ("ru", "uz-cyrl"):
            for row in entry["people"][lang]:
                for word in re.findall(r"\w+", row["full_name"] + " " + row["position"]):
                    assert not (re.search("[а-яёА-ЯЁўқғҳЎҚҒҲ]", word) and re.search("[A-Za-z]", word)), word


def test_grid_table_stacks_wide_simple_tables():
    """Широкая таблица без объединений на телефоне показывается карточками с подписями столбцов."""
    data = [["№", "Услуга", "Получатели", "Форма"], ["1", "Субсидия", "Граждане", "Электронная"]]
    grid = grid_table({"data": data, "mergeCells": [], "cell": []}, 1)
    assert grid["stack"] is True
    assert [cell["label"] for cell in grid["body"][0]] == data[0]
    assert grid["body"][0][0]["index"] is True  # «№» становится номером карточки
    narrow = grid_table({"data": [row[1:3] for row in data], "mergeCells": [], "cell": []}, 1)
    assert narrow["stack"] is False and "label" not in narrow["body"][0][0]
    merged = grid_table({"data": data, "mergeCells": [{"row": 1, "col": 2, "rowspan": 1, "colspan": 2}], "cell": []}, 1)
    assert merged["stack"] is False
