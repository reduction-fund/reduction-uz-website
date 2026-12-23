"""Разметка и стили, от которых зависит вид сайта в разных браузерах, на телефоне и на бумаге."""

import re
from datetime import datetime, timedelta, timezone

import pytest
from django.conf import settings
from django.template import Context, Template
from django.test import Client, override_settings

STATIC = settings.BASE_DIR / "static"
TEMPLATES = settings.BASE_DIR / "templates"


def css(name: str) -> str:
    return re.sub(r"/\*.*?\*/", "", (STATIC / "css" / name).read_text(encoding="utf-8"), flags=re.S)


def media_blocks(text: str) -> list[tuple[str, str]]:
    """[(условие @media или "", содержимое)] — верхний уровень файла стилей."""
    blocks, position = [], 0
    for match in re.finditer(r"@media ([^{]+)\{", text):
        if match.start() < position:
            continue
        blocks.append(("", text[position : match.start()]))
        depth, end = 1, match.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[end], 0)
            end += 1
        blocks.append((match.group(1).strip(), text[match.end() : end - 1]))
        position = end
    return [*blocks, ("", text[position:])]


def test_dark_theme_is_never_printed():
    """Тёмная тема — только для экрана: на бумаге светлый текст не виден."""
    places = [condition for condition, body in media_blocks(css("site.css")) if "color-scheme: dark" in body]
    assert len(places) == 2  # выбранная посетителем и системная
    assert all(condition.startswith("screen") for condition in places)


def test_screen_height_has_a_fallback():
    """dvh понимают не все браузеры: перед ним должна стоять высота в vh."""
    for name in ("site.css", "motion.css", "assistant.css"):
        for match in re.finditer(r"([\w-]+): ([^;{}]*\ddvh[^;{}]*);", css(name)):
            before = css(name)[: match.start()].rsplit("{", 1)[1]
            fallback = f"{match.group(1)}: {match.group(2).replace('dvh', 'vh')};"
            assert fallback in before, f"{name}: {match.group(0)}"


def test_state_is_reset_when_the_visitor_leaves():
    """Safari и Firefox по «Назад» показывают страницу из памяти: меню и отметки возвращаем заранее."""
    for name in ("motion.js", "site.js"):
        assert 'addEventListener("pagehide"' in (STATIC / "js" / name).read_text(encoding="utf-8")


def test_machine_readable_time_has_no_microseconds():
    moment = datetime(2026, 12, 23, 9, 5, 7, 123456, tzinfo=timezone(timedelta(hours=5)))
    template = Template("{% load site_tags %}{{ moment|isotime }}|{{ day|isotime }}|{{ none|isotime }}")
    html = template.render(Context({"moment": moment, "day": moment.date(), "none": None}))
    assert html == "2026-12-23T09:05:07+05:00|2026-12-23|"
    for path in TEMPLATES.rglob("*.html"):
        assert not re.search(r"\|date:['\"]c['\"]", path.read_text(encoding="utf-8")), path


@pytest.mark.parametrize("path", ["/robots.txt", "/speculation-rules.json"])
def test_service_files_answer_head_requests(db, path):
    assert Client().head(path).status_code == 200


def test_favicon_address(db):
    response = Client().get("/favicon.ico")
    assert response.status_code == 302
    assert response["Location"].endswith(".png") and "favicon-32" in response["Location"]


@override_settings(DEBUG=False)
def test_search_forms_have_different_names(site_tree):
    """Две формы поиска на странице: программы чтения с экрана различают их по названию."""
    for address in ("/ru/search/", "/ru/no-such-page/"):
        html = Client().get(address).content.decode()
        forms = re.findall(r'<form class="search-form[^>]*>', html)
        assert len(forms) == 2
        assert sum("aria-label=" in form for form in forms) == 1


def test_headings_go_in_order_on_phones(site_tree):
    """Меню раздела на телефоне свёрнуто, но его заголовок остаётся: после h1 идёт h2, а не h3."""
    html = Client().get("/ru/fund/leadership/").content.decode()
    menu = html.split('class="section-menu__full"')[1]
    assert re.search(r'<h2 class="section-menu__compact-title">\s*<span class="visually-hidden">', menu)
