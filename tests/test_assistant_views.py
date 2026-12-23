"""Помощник: экраны, вопросы, защита адресов, счётчики, окно на страницах и раздел админки."""

import json
import logging
import re

import pytest
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone, translation
from wagtail.models import Page, PageViewRestriction

from assistant import nodes, views
from assistant.content import html_blocks
from assistant.models import Answer, AssistantCounter, AssistantSettings, LegalSource
from core.languages import LANGUAGE_META
from core.pagecache import current_version
from pages.models import Person, PersonListPage, StandardPage

LANGS = tuple(LANGUAGE_META)
MAY_CHANGE = {
    "uz-latn": "Qonunçilik özgarsa, bu summalar ham özgarişi mumkin.",
    "uz-cyrl": "Қонунчилик ўзгарса, бу суммалар ҳам ўзгариши мумкин.",
    "ru": "При изменении законодательства эти суммы могут измениться.",
    "en": "These amounts may change if the legislation changes.",
}


@pytest.fixture(autouse=True)
def fresh(site_tree):
    views.questions_limit.clear()
    views.events_limit.clear()


def get(client, node, lang="ru", **params):
    return client.get(f"/assistant/{lang}/{node}/", params)


def post(client, name="ask", lang="ru", body=None, **headers):
    data = json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body
    return client.post(f"/assistant/{lang}/{name}/", data, content_type="application/json", **headers)


def ask(client, question, lang="ru", **headers):
    return post(client, "ask", lang, {"question": question}, **headers)


def texts(data) -> str:
    return json.dumps(data, ensure_ascii=False)


# ---------- Экраны ----------


@pytest.mark.parametrize("lang", LANGS)
def test_every_screen_opens(client, lang):
    """Обходит все экраны, до которых можно дойти кнопками."""
    queue = ["home", "menu", *(f"a/{key}" for key in Answer.objects.values_list("key", flat=True))]
    seen = set()
    while queue:
        name = queue.pop()
        if name in seen:
            continue
        seen.add(name)
        response = get(client, name, lang)
        assert response.status_code == 200, name
        data = response.json()
        assert data["lang"] == LANGUAGE_META[lang]["hreflang"]
        assert data["title"] and data["blocks"], name
        for item in data["buttons"]:
            assert item["label"] and bool(item.get("node")) != bool(item.get("url")), name
            queue += [item["node"]] if item.get("node") else []
        queue += [block["node"] for block in data["blocks"] if block.get("node")]
    assert len(seen) > 100


def test_answer_shows_sums_legal_basis_and_page(client):
    data = get(client, "a/loan-equipment").json()
    assert "50 БРВ (22\u00a0000\u00a0000\u00a0сумов)" in texts(data)
    law = next(block for block in data["blocks"] if block["type"] == "law")
    assert law["points"] == "Пункты: 95–106"
    assert law["url"] == "https://lex.uz/ru/docs/-7428395#-8045896"
    assert "2026" in law["note"]
    assert any(block["type"] == "link" and block["url"] == "/ru/services/loan/" for block in data["blocks"])
    assert data["rate"] == "loan-equipment"
    note = next(block for block in data["blocks"] if block["type"] == "note")
    assert "440\u00a0000" in note["text"] and note["url"] == "https://lex.uz/docs/8283680"


@pytest.mark.parametrize(
    ("lang", "sum_text"),
    [
        ("uz-latn", "22\u00a0000\u00a0000\u00a0söm"),
        ("uz-cyrl", "22\u00a0000\u00a0000\u00a0сўм"),
        ("ru", "22\u00a0000\u00a0000\u00a0сумов"),
        ("en", "22,000,000\u00a0soums"),
    ],
)
def test_sums_in_every_language(client, lang, sum_text):
    assert sum_text in texts(get(client, "a/loan-equipment", lang).json())


@pytest.mark.parametrize(
    ("lang", "note"),
    [
        ("uz-latn", ("440 000 söm", "1 sentabr 2026")),
        ("uz-cyrl", ("440 000 сўм", "1 сентябр 2026")),
        ("ru", ("440 000 сумов", "1 сентября 2026")),
        ("en", ("440,000 soums", "1 September 2026")),
    ],
)
def test_base_amount_and_its_date_are_shown(client, lang, note):
    for name in ("a/loan-equipment", "a/bhm"):
        data = texts(get(client, name, lang).json()).replace("\u00a0", " ")
        assert all(part in data for part in note), name


@pytest.mark.parametrize(
    ("lang", "exprisoner", "silk", "note"),
    [
        (
            "uz-latn",
            "MHTEKMning 10 baravari (13 600 000 söm)",
            "MHTEKMning 2 baravaridan (2 720 000 söm)",
            "1 MHTEKM = 1 360 000 söm. Amal qiliş sanasi: 1 sentabr 2026. "
            "Qonunçilik özgarsa, bu summalar ham özgarişi mumkin.",
        ),
        (
            "uz-cyrl",
            "МҲТЭКМнинг 10 баравари (13 600 000 сўм)",
            "МҲТЭКМнинг 2 бараваридан (2 720 000 сўм)",
            "1 МҲТЭКМ = 1 360 000 сўм. Амал қилиш санаси: 1 сентябр 2026. "
            "Қонунчилик ўзгарса, бу суммалар ҳам ўзгариши мумкин.",
        ),
        (
            "ru",
            "10 МРОТ (13 600 000 сумов)",
            "2 МРОТ (2 720 000 сумов)",
            "1 МРОТ = 1 360 000 сумов. Действует с 1 сентября 2026. "
            "При изменении законодательства эти суммы могут измениться.",
        ),
        (
            "en",
            "10 minimum wages (13,600,000 soums)",
            "2 minimum wages (2,720,000 soums)",
            "1 minimum wage = 1,360,000 soums. In force since 1 September 2026. "
            "These amounts may change if the legislation changes.",
        ),
    ],
)
def test_minimum_wage_sums_with_their_date(client, lang, exprisoner, silk, note):
    """Сумма, дата и предупреждение видны посетителю целиком, а не только сокращение «МРОТ»."""
    for name, amount in (("a/subsidy-exprisoner", exprisoner), ("a/compensation-silk", silk)):
        blocks = get(client, name, lang).json()["blocks"]
        facts = next(block for block in blocks if block["type"] == "facts")
        values = " | ".join(item["value"] for item in facts["items"]).replace("\u00a0", " ")
        assert amount in values, name
        assert note in [block.get("text", "").replace("\u00a0", " ") for block in blocks], name


def test_every_language_shows_the_same_sums(client):
    """Опечатка в сокращении на одном языке убирает сумму: числа сверяются по всем ответам."""
    with_sums = set()
    for key in Answer.objects.values_list("key", flat=True):
        shown = {}
        for lang in LANGS:
            text = texts(get(client, f"a/{key}", lang).json()).replace("\u00a0", " ")
            sums = re.findall(r"(\d{1,3}(?:[ ,]\d{3})+) (?:söm|сўм|сумов|soums)", text)
            shown[lang] = sorted(re.sub(r"\D", "", value) for value in sums)
        assert all(sums == shown["ru"] for sums in shown.values()), (key, shown)
        if shown["ru"]:
            with_sums.add(key)
            for lang, warning in MAY_CHANGE.items():
                assert warning in texts(get(client, f"a/{key}", lang).json()), (key, lang)
    assert len(with_sums) == 15  # 14 ответов с размером помощи и «Что такое БРВ и МРОТ»


# Уточнённые формулировки: проверяется то, что получает посетитель, а не файлы с текстами.
CORRECTED = {
    "not-in-registry": (
        "Nizomda aytilmagan",
        "Низомда айтилмаган",
        "в Положении не сказано, что заявитель должен быть",
        "the Regulation does not say that the applicant must be",
    ),
    "review-time": (
        "unga 3 iş kuni berilgan",
        "унга 3 иш куни берилган",
        "для неё указано 3 рабочих дня",
        "gives it 3 working days",
    ),
    "who": (
        "şartlarini Jamğarmadan aniqlaştiring",
        "шартларини Жамғармадан аниқлаштиринг",
        "условия уточните у Фонда",
        "check the conditions with the Fund",
    ),
    "repay": (
        "Jamğarmaning gov.uz sahifasida",
        "Жамғарманинг gov.uz саҳифасида",
        "странице Фонда на gov.uz",
        "Fund’s page on gov.uz",
    ),
    "subsidy-exprisoner": (
        "hunarmandçilik kabi yönalişlardagi",
        "ҳунармандчилик каби йўналишлардаги",
        "в таких направлениях, как",
        "in areas such as",
    ),
    "subsidy-solar": (
        "Foydalanuvçi sifatida röyxatdan ötib",
        "Фойдаланувчи сифатида рўйхатдан ўтиб",
        "как зарегистрированный пользователь",
        "you are the registered user",
    ),
    "apply": (
        "ariza beruvçining xohişiga köra",
        "ариза берувчининг хоҳишига кўра",
        "по желанию заявителя",
        "at the applicant’s choice",
    ),
    "repay-defer": (
        "imtiyozli davr faqat bitta ssuda turi uçun",
        "имтиёзли давр фақат битта ссуда тури учун",
        "Льготный период в Положении есть только",
        "a grace period for one type only",
    ),
    "subsidy-rent": (
        "ijaraga beruvçiga ötkazadi",
        "ижарага берувчига ўтказади",
        "напрямую арендодателю",
        "pays the landlord directly",
    ),
    "nonreturn": (
        "xabarnomadan keyin ham kamçilik tuzatilmagan bölsa, yordamni qaytariş kerak",
        "хабарномадан кейин ҳам камчилик тузатилмаган бўлса, ёрдамни қайтариш керак",
        "не исправили это после уведомления, помощь придётся вернуть",
        "did not correct this after a notice, you will have to return the support",
    ),
}


@pytest.mark.parametrize("key", CORRECTED)
def test_corrected_wording_is_shown_in_every_language(client, key):
    for lang, phrase in zip(("uz-latn", "uz-cyrl", "ru", "en"), CORRECTED[key], strict=True):
        assert phrase in texts(get(client, f"a/{key}", lang).json()), lang


def test_translations_are_marked_as_unofficial(client):
    for lang, mark in (("ru", "перевод неофициальный"), ("en", "unofficial translation")):
        assert mark in texts(get(client, "a/loan", lang).json())
    for lang in ("uz-latn", "uz-cyrl"):
        assert "tarjima" not in texts(get(client, "a/loan", lang).json())
        assert "таржима" not in texts(get(client, "a/loan", lang).json())


def test_no_sums_without_base_amount(client):
    AssistantSettings.objects.update(base_amount=None, min_wage=None)
    data = texts(get(client, "a/loan-equipment").json())
    assert "50 БРВ" in data and "сумов" not in data


def test_law_screen_quotes_the_right_clause(client):
    data = get(client, "law/loan-equipment").json()
    quotes = [block for block in data["blocks"] if block["type"] == "quote"]
    assert quotes[0]["text"].startswith("95. Ijtimoiy reyestrga kiritilgan oila")
    assert quotes[0]["url"].endswith("#-8045896")
    definition = next(block for block in get(client, "law/loan").json()["blocks"] if block["type"] == "quote")
    assert "ssuda — " in definition["text"] and "Ishsiz — " not in definition["text"]


def test_expand_points():
    known = ["2", "81", "82", "82¹", "82²", "83", "106", "106¹", "106¹⁰", "107"]
    assert nodes.expand_points("2, 82–83", known) == ["2", "82", "82¹", "82²", "83"]
    assert nodes.expand_points("106¹–106¹³", known) == ["106¹", "106¹⁰"]
    assert nodes.expand_points("999, текст", known) == []


@pytest.mark.parametrize(
    "name",
    [
        "a/none",
        "law/hello",
        "p/999999",
        "p/abc",
        "p/1",
        "point/act158/999",
        "point/none/1",
        "x",
        "p/0/1-1",
        "p/²",
        "p/33/²",
    ],
)
def test_unknown_screens(client, name):
    assert get(client, name).status_code == 404


def test_unknown_language_and_methods(client):
    assert client.get("/assistant/de/home/").status_code == 404
    assert client.post("/assistant/ru/home/").status_code == 405
    assert client.get("/assistant/ru/ask/").status_code == 405


def test_hidden_answer_is_not_available(client):
    Answer.objects.filter(key="grant").update(live=False)
    assert get(client, "a/grant").status_code == 404
    assert "a/grant" not in texts(get(client, "home").json())


def test_unpublished_and_private_pages_are_not_shown(client, site_tree):
    section = Page.objects.get(slug="fund", locale__language_code="ru")
    draft = StandardPage(title="Черновик", slug="draft", live=False)
    closed = StandardPage(title="Закрытая", slug="closed", intro="Секретный текст")
    section.add_child(instance=draft)
    section.add_child(instance=closed)
    assert get(client, f"p/{closed.pk}").status_code == 200
    PageViewRestriction.objects.create(page=closed, restriction_type=PageViewRestriction.LOGIN)
    assert get(client, f"p/{draft.pk}").status_code == 404
    assert get(client, f"p/{closed.pk}").status_code == 404
    assert "Закрытая" not in texts(get(client, f"p/{section.pk}").json())
    foreign = Page.objects.get(slug="fund", locale__language_code="en")
    assert get(client, f"p/{foreign.pk}").status_code == 404  # страница другого языка


def test_page_items_open_by_buttons(client, site_tree):
    section = Page.objects.get(slug="fund", locale__language_code="ru")
    page = StandardPage(
        title="Вопросы",
        slug="questions-demo",
        body=[
            ("paragraph", "<p>Вступление со <b>словом</b> и <a href='https://lex.uz/'>ссылкой</a>.</p>"),
            ("accordion", {"heading": "", "items": [{"title": "Первый вопрос", "body": "<p>Первый ответ</p>"}]}),
        ],
    )
    section.add_child(instance=page)
    data = get(client, f"p/{page.pk}").json()
    assert {"t": "словом", "b": 1} in data["blocks"][0]["runs"]
    assert any(run.get("href") == "https://lex.uz/" for run in data["blocks"][0]["runs"])
    item = next(b for b in data["buttons"] if b["label"] == "Первый вопрос")
    assert "Первый ответ" in texts(get(client, item["node"]).json())


def test_region_question_shows_the_representative(client, site_tree):
    page = PersonListPage.objects.get(locale__language_code="ru", slug="regional-representatives")
    page.people.set(
        [Person(full_name="Тестов Тест", position="Специалист", region="bukhara", phone="+998 00 000 00 00")]
    )
    page.save()
    data = ask(client, "Кто представляет фонд в Бухаре?").json()
    assert data["title"] == "Бухарская область" and "Тестов Тест" in texts(data)
    assert "Бухарская область" in texts(get(client, "a/regions").json()["buttons"])


def test_questions_about_the_open_page(client, site_tree):
    loan = Page.objects.get(slug="loan", locale__language_code="ru")
    data = get(client, "home", page=loan.pk).json()
    assert data["hints"]["title"] == f"Вопросы по теме «{loan.title}»"
    assert {"a/loan-howto"} <= {item["node"] for item in data["hints"]["buttons"]}
    for page in ("", "0", "abc", "9" * 30, "²"):
        assert "hints" not in get(client, "home", page=page).json()


def test_html_becomes_plain_blocks():
    blocks = html_blocks(
        '<h3>Заголовок</h3><p>Текст <script>alert(1)</script><a href="javascript:alert(1)">нельзя</a> '
        '<a href="/ru/">можно</a></p><ul><li>Один<ul><li>Два</li></ul></li></ul>хвост'
    )
    assert blocks[0] == {"type": "h", "text": "Заголовок"}
    links = [run.get("href") for run in blocks[1]["runs"] if run.get("href")]
    assert links == ["/ru/"]
    assert blocks[2]["items"] == [[{"t": "Один"}], [{"t": "Два"}]]
    assert blocks[3]["runs"] == [{"t": "хвост"}]


# ---------- Вопросы ----------


def test_question_gets_an_answer(client):
    data = ask(client, "как получить ссуду").json()
    assert (data["outcome"], data["node"], data["title"]) == ("answer", "a/loan-howto", "Как получить ссуду")
    shown = {item.get("node") for item in data["buttons"]}
    assert not shown & {item["node"] for item in data.get("hints", {}).get("buttons", [])}  # без повторов


def test_unknown_question_is_answered_honestly(client):
    data = ask(client, "какая завтра погода в Ташкенте").json()
    assert data["outcome"] == "none"
    assert "не удалось найти подтверждённую информацию" in texts(data["blocks"])
    assert data["buttons"][0]["url"] == "https://t.me/KQDMJ_chatbot"


def test_unclear_question_offers_topics(client):
    data = ask(client, "сколько мне осталось до субсидии на другое дело").json()
    assert data["outcome"] in ("suggest", "answer")
    assert data["buttons"]


def test_personal_data_is_refused(client):
    data = ask(client, "проверьте 31234567890123").json()
    assert data["outcome"] == "personal" and "31234567890123" not in texts(data)


def test_operator_button_follows_settings(client):
    AssistantSettings.objects.update(operator_url="")
    assert all("url" not in item for item in ask(client, "курс доллара").json()["buttons"])


def test_disabled_assistant(client):
    AssistantSettings.objects.update(enabled=False)
    assert get(client, "home").status_code == 404
    assert ask(client, "ссуда").status_code == 404
    assert post(client, "event", body={"event": "open"}).status_code == 404


# ---------- Защита ----------


@pytest.mark.parametrize(
    "body",
    ["", "{", "[]", '"x"', "null", '{"question": 5}', '{"question": null}', "{}", '{"question": "  "}', "[" * 3000],
)
def test_malformed_questions(client, body):
    assert post(client, body=body).status_code == 400


def test_question_size_limits(client):
    assert ask(client, "ссуда " * 50).status_code == 200  # 300 знаков вместе с пробелом в конце
    assert ask(client, "я" * 301).status_code == 400
    assert ask(client, "я" * 5000).status_code == 400


def test_wrong_content_type(client):
    assert client.post("/assistant/ru/ask/", {"question": "ссуда"}).status_code == 400
    response = client.post("/assistant/ru/ask/", '{"question": "ссуда"}', content_type="text/plain")
    assert response.status_code == 400


def test_requests_from_other_sites_are_refused(client):
    assert ask(client, "ссуда", HTTP_ORIGIN="https://example.org").status_code == 400
    assert ask(client, "ссуда", HTTP_SEC_FETCH_SITE="cross-site").status_code == 400
    assert ask(client, "ссуда", HTTP_ORIGIN="http://testserver", HTTP_SEC_FETCH_SITE="same-origin").status_code == 200


def test_control_characters_do_not_break_the_search(client):
    assert ask(client, "как\u0000 получить\u200b\n ссуду\u202e").json()["node"] == "a/loan-howto"


def test_question_is_never_echoed_or_logged(client, caplog):
    secret = "<img src=x onerror=alert(1)> уникальнаяфраза"
    with caplog.at_level(logging.DEBUG):
        response = ask(client, secret)
    assert "уникальнаяфраза" not in response.content.decode() and "onerror" not in response.content.decode()
    assert "уникальнаяфраза" not in caplog.text
    assert not AssistantCounter.objects.filter(topic__icontains="уникальн").exists()


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(views.questions_limit, "limit", 3)
    assert [ask(client, "ссуда").status_code for _ in range(4)] == [200, 200, 200, 429]
    assert ask(client, "ссуда", REMOTE_ADDR="10.0.0.9").status_code == 200  # другой посетитель не страдает


def test_responses_are_safe_to_cache(client):
    response = get(client, "home")
    assert response["Cache-Control"] == "public, max-age=300"
    assert response["X-Robots-Tag"] == "noindex"
    assert not response.cookies
    response = ask(client, "ссуда")
    assert response["Cache-Control"] == "no-store" and not response.cookies


# ---------- Счётчики ----------


def test_counters_store_only_numbers(client):
    ask(client, "как получить ссуду")
    ask(client, "как взять ссуду")
    ask(client, "погода")
    get(client, "a/grant")
    post(client, "event", body={"event": "open"})
    post(client, "event", body={"event": "yes", "topic": "grant"})
    rows = set(AssistantCounter.objects.values_list("day", "language", "event", "outcome", "topic", "count"))
    today = timezone.localdate()
    assert rows == {
        (today, "ru", "ask", "answer", "loan-howto", 2),
        (today, "ru", "ask", "none", "", 1),
        (today, "ru", "view", "", "grant", 1),
        (today, "ru", "open", "", "", 1),
        (today, "ru", "yes", "", "grant", 1),
    }


@pytest.mark.parametrize(
    "body",
    [
        {"event": "hack"},
        {"event": ["open"]},
        {},
        {"event": "yes"},
        {"event": "yes", "topic": "нет-такой"},
        {"event": "yes", "topic": "\x00"},
        {"event": "yes", "topic": ["grant"]},
    ],
)
def test_wrong_events_are_refused(client, body):
    assert post(client, "event", body=body).status_code == 400
    assert not AssistantCounter.objects.exists()


def test_counters_do_not_reset_page_cache(client, django_capture_on_commit_callbacks):
    version = current_version()
    with django_capture_on_commit_callbacks(execute=True):
        ask(client, "ссуда")
        post(client, "event", body={"event": "open"})
    assert current_version() == version
    with django_capture_on_commit_callbacks(execute=True):
        Answer.objects.get(key="loan").save()
    assert current_version() != version  # а правка ответа — сбрасывает


# ---------- Окно на страницах сайта ----------


@pytest.mark.parametrize(
    ("url", "api", "label"),
    [
        ("/", "uz-latn", "Yordamçi"),
        ("/ru/", "ru", "Помощник"),
        ("/uz-cyrl/", "uz-cyrl", "Ёрдамчи"),
        ("/en/", "en", "Ask"),
    ],
)
def test_widget_is_on_every_page(client, url, api, label):
    html = client.get(url).content.decode()
    assert f'data-api="/assistant/{api}/"' in html
    assert label in html and "js/assistant.js" in html
    widget = html[html.index("data-assistant") :]
    assert " style=" not in widget and "onclick" not in widget  # строгая CSP: только внешние файлы


def test_widget_disappears_when_disabled(client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        options = AssistantSettings.load()
        options.enabled = False
        options.save()
    html = client.get("/ru/").content.decode()
    assert "data-assistant" not in html and "assistant.js" not in html


def test_switching_off_keeps_answers_settings_and_counters(client):
    Answer.objects.filter(key="loan").update(text_ru="<p>Исправлено сотрудником</p>")
    AssistantSettings.objects.update(base_amount=500_000, operator_url="https://t.me/example")
    get(client, "a/loan")

    def stored():
        options = AssistantSettings.objects.values().get()
        options.pop("enabled")
        return (
            options,
            list(Answer.objects.order_by("key").values()),
            list(LegalSource.objects.values()),
            list(AssistantCounter.objects.values()),
        )

    before = stored()
    assert before[3]
    for enabled, status in ((False, 404), (True, 200)):
        options = AssistantSettings.objects.get()
        options.enabled = enabled
        options.save()
        call_command("load_assistant", "--once")  # выполняется при каждом запуске сайта
        assert stored() == before
        assert get(client, "home").status_code == status
    assert "Исправлено сотрудником" in texts(get(client, "a/loan").json())


def test_site_works_when_the_assistant_fails(client, monkeypatch):
    from django.db import DatabaseError

    def broken(*args, **kwargs):
        raise DatabaseError("нет таблицы")

    monkeypatch.setattr(AssistantSettings, "load", broken)
    cache.clear()
    response = client.get("/ru/")
    assert response.status_code == 200 and "data-assistant" not in response.content.decode()


def test_error_pages_have_the_widget(client):
    response = client.get("/ru/net-takoy-stranicy/")
    assert response.status_code == 404 and "data-assistant" in response.content.decode()


# ---------- Админка ----------


@pytest.fixture
def staff(client, django_user_model):
    call_command("setup_roles", verbosity=0)

    def login(group):
        user = django_user_model.objects.create_user(f"user-{group}", password="x")  # noqa: S106
        user.groups.add(Group.objects.get(name=group))
        client.force_login(user)

    return login


def test_admin_pages(client, staff):
    staff("Администраторы")
    answer = Answer.objects.get(key="loan")
    source = LegalSource.objects.get()
    for url in (
        reverse("assistant_stats"),
        reverse(Answer.snippet_viewset.get_url_name("list")),
        reverse(Answer.snippet_viewset.get_url_name("edit"), args=[answer.pk]),
        reverse(Answer.snippet_viewset.get_url_name("add")),
        reverse(LegalSource.snippet_viewset.get_url_name("edit"), args=[source.pk]),
        reverse("wagtailsettings:edit", args=["assistant", "assistantsettings"]),
    ):
        assert client.get(url, follow=True).status_code == 200, url
    home = client.get(reverse("wagtailadmin_home")).content.decode()
    assert reverse("assistant_stats") in home  # пункт меню «Помощник → Статистика»


def test_editors_do_not_manage_the_assistant(client, staff):
    staff("Редакторы")
    assert client.get(reverse("assistant_stats")).status_code in (302, 403)
    assert client.get(reverse(Answer.snippet_viewset.get_url_name("list"))).status_code in (302, 403)


def test_stats_page(client, staff):
    ask(client, "как получить ссуду")
    ask(client, "погода")
    post(client, "event", body={"event": "open"})
    staff("Администраторы")
    for days in ("", "7", "90", "5000", "x"):
        response = client.get(reverse("assistant_stats"), {"days": days})
        html = response.content.decode()
        assert response.status_code == 200
        assert "Как получить ссуду" in html and "50&nbsp;%" in html
        assert " style=" not in html[html.index("as-stats") : html.index("as-stats__note")]
    AssistantCounter.objects.all().delete()
    assert "ещё не пользовались" in client.get(reverse("assistant_stats")).content.decode()


def test_interface_language_does_not_leak(client):
    """Ответ на другом языке не меняет язык следующих страниц."""
    with translation.override("uz-latn"):
        ask(client, "как получить грант", lang="uz-latn")
        assert translation.get_language() == "uz-latn"
