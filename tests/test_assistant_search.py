"""Понимание вопросов: 250 вопросов на четырёх языках с опечатками, старой латиницей и посторонними темами."""

from pathlib import Path

import pytest
from django.utils import translation

from assistant import nodes, search
from assistant.models import Answer
from assistant.textnorm import edit_distance, fold, raw_words, tokens
from core.languages import LANGUAGE_META

DATA = Path(__file__).parent / "data"


def questions(name: str) -> list[tuple[str, set[str], str]]:
    rows = []
    for line in (DATA / name).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            lang, expected, text = (part.strip() for part in line.split("|"))
            rows.append((lang, set(expected.split("/")), text))
    return rows


def measure(name: str) -> dict:
    """Доли: верный ответ сразу; верный ответ сразу или среди предложенных; ответы на посторонние вопросы."""
    result = {"count": 0, "right": 0, "offered": 0, "wrong": [], "foreign": 0, "foreign_answered": []}
    for lang, expected, text in questions(name):
        found = search.ask(text, lang)
        keys = [node[2:] for node in [*found.nodes, *found.similar] if node.startswith("a/")]
        if expected == {"-"}:
            result["foreign"] += 1
            if found.outcome not in ("none", "suggest"):
                result["foreign_answered"].append((text, keys))
            continue
        result["count"] += 1
        right = found.outcome == "answer" and keys[0] in expected
        right = right or (found.outcome == "page" and "regions" in expected)
        result["right"] += right
        result["offered"] += right or bool(expected & set(keys))
        if not right and found.outcome == "answer":
            result["wrong"].append((text, keys))
    return result


def test_tuning_questions(db):
    result = measure("assistant_questions.txt")
    assert result["count"] >= 135 and result["foreign"] >= 15
    assert result["foreign_answered"] == []
    assert result["right"] / result["count"] >= 0.9, result
    assert result["offered"] / result["count"] >= 0.95, result
    assert len(result["wrong"]) <= 4, result["wrong"]


def test_control_questions(db):
    """Вопросы, по которым поиск не настраивали: показывают, как он поведёт себя с посетителями."""
    result = measure("assistant_questions_control.txt")
    assert result["count"] >= 85
    assert result["foreign_answered"] == []
    assert result["right"] / result["count"] >= 0.8, result
    assert result["offered"] / result["count"] >= 0.93, result
    assert len(result["wrong"]) <= 4, result["wrong"]


@pytest.mark.parametrize("lang", LANGUAGE_META)
def test_recorded_questions_always_open_their_answer(db, lang):
    """Название ответа и каждая строка «Как об этом спрашивают» ведут именно к этому ответу."""
    asked = [
        (text, f"a/{answer.key}")
        for answer in Answer.objects.all()
        for text in [answer.value("label", lang), *answer.value("questions", lang).splitlines()]
    ]
    assert len(asked) > 400
    owners: dict[str, set[str]] = {}
    for text, node in asked:
        owners.setdefault(" ".join(raw_words(text)), set()).add(node)
    wrong = []
    for text, node in asked:
        found = search.ask(text, lang)
        region = node == "a/regions" and found.outcome == "page"  # назван регион: сразу его представитель
        if not region and not (found.outcome == "answer" and found.nodes[0] in owners[" ".join(raw_words(text))]):
            wrong.append((text, found.nodes))
    assert wrong == []


@pytest.mark.parametrize(
    ("text", "page_lang", "lang"),
    [
        ("loan for greenhouse", "ru", "en"),
        ("как получить грант", "uz-latn", "ru"),
        ("kak vzyat ssudu", "uz-latn", "ru"),
        ("ssudani qanday olaman", "ru", "uz-latn"),
        ("ссудани қандай оламан", "ru", "uz-cyrl"),
        ("грант", "uz-cyrl", "uz-cyrl"),
        ("grant", "ru", "ru"),
    ],
)
def test_reply_is_in_the_language_of_the_question(db, text, page_lang, lang):
    assert search.ask(text, page_lang).lang == lang


def test_spelling_variants_are_equal():
    variants = ["jamgʻarma", "jamg'arma", "jamg‘arma", "jamğarma", "жамғарма", "JAMĞARMA"]
    assert {fold(word) for word in variants} == {"jamgarma"}
    assert tokens("ссуду", "ru") == tokens("ssudu", "ru") == tokens("судду", "ru") == tokens("кредит", "ru")
    assert tokens("суд", "ru") != tokens("ссуда", "ru")  # «подать в суд» — не о ссуде


def test_edit_distance():
    assert edit_distance("ssuda", "ssuda", 2) == 0
    assert edit_distance("subsidiya", "subsidya", 2) == 1
    assert edit_distance("grant", "gratn", 2) == 1  # соседние буквы местами
    assert edit_distance("grant", "teplitsa", 2) == 3  # дальше предела не считаем


def test_empty_and_filler_questions(db):
    for text in ("?", "...", "а как же", "😀"):
        assert search.ask(text, "ru").outcome == "none"


def test_greeting_does_not_hide_the_question(db):
    assert search.ask("Здравствуйте!", "ru").nodes == ["a/hello"]
    assert search.ask("Здравствуйте! Как получить грант?", "ru").nodes[0] == "a/grant"


def test_index_follows_changes_in_the_cms(db, django_capture_on_commit_callbacks):
    assert search.ask("хрустальный глобус", "ru").outcome == "none"
    with django_capture_on_commit_callbacks(execute=True):
        answer = Answer(key="globe", label_ru="Хрустальный глобус", text_ru="<p>Проверка.</p>")
        answer.save()
    assert search.ask("хрустальный глобус", "ru").nodes == ["a/globe"]
    with django_capture_on_commit_callbacks(execute=True):
        answer.live = False
        answer.save()
    assert search.ask("хрустальный глобус", "ru").outcome == "none"


def test_law_text_is_quoted_when_there_is_no_ready_answer(db):
    found = search.ask("tomorqa yerining mavjudligi haqiqiy ehtiyoj joyiga chiqqan holda", "uz-latn")
    assert found.outcome == "law"
    with translation.override("uz-latn"):
        node = nodes.build(found.nodes[0])
    quote = next(block for block in node["blocks"] if block["type"] == "quote")
    assert "tomorqa yerining mavjudligi" in quote["text"]
    assert quote["url"].startswith("https://lex.uz/uz/docs/-7428395#-")


@pytest.mark.parametrize(
    "text",
    [
        "мой пинфл 31234567890123",
        "карта 8600 1234 5678 9012",
        "паспорт AA1234567",
        "АА 1234567",
        "позвоните +998 90 123 45 67",
        "998901234567",
        "пишите на name@example.uz",
    ],
)
def test_personal_data_is_recognised(text):
    assert search.has_personal_data(text)


@pytest.mark.parametrize(
    "text", ["сколько 50 БРВ", "постановление 158 от 11.03.2025", "22 000 000 сумов на 3 года", "ПП-330 2024 года"]
)
def test_ordinary_numbers_are_not_personal_data(text):
    assert not search.has_personal_data(text)
