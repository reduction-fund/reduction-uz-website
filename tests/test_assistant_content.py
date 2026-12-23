"""База помощника: ответы на четырёх языках, их числа и пункты закона, загрузка в базу данных."""

import json
import re

import pytest

from assistant import seeding
from assistant.content import plain
from assistant.models import Answer, AssistantSettings, LegalSource
from assistant.nodes import expand_points, split_points
from core.languages import LANGUAGE_META, field_suffix
from core.models import ContentImport

LANGS = tuple(LANGUAGE_META)
SEED = seeding.read_seed()
POINTS = split_points(SEED["act"]["text"])
# Числа, которых нет в пунктах: количество видов помощи и пример расчёта.
EXPLAINED = {"loan": {4}, "bhm": {50}, "about": {23, 330}}

UNITS = {word: n for n, word in enumerate("bir ikki uch toʻrt besh olti yetti sakkiz toʻqqiz".split(), start=1)}
TENS = {word: n * 10 for n, word in enumerate("oʻn yigirma oʻttiz qirq ellik oltmish yetmish sakson".split(), start=1)}


def uzbek_numbers(text: str) -> set[int]:
    """Числа в тексте закона: и цифрами, и словами («oʻn besh ish kunida» → 15)."""
    numbers = {int(number) for number in re.findall(r"\d+", text)}
    words = re.findall(r"[a-zʻʼ]+", text.lower())

    def unit(word):
        return next(
            (value for name, value in UNITS.items() if re.fullmatch(name + r"(ta|tagacha|nafar|dan)?", word)), 0
        )

    for word, following in zip(words, [*words[1:], ""], strict=True):
        if value := unit(word):
            numbers.add(value)
        if word in TENS:
            numbers |= {TENS[word], TENS[word] + unit(following)}
    return numbers


def test_all_languages_have_the_same_answers():
    texts = {
        lang: seeding.parse_answers((seeding.SEED_DIR / f"{lang}.txt").read_text(encoding="utf-8")) for lang in LANGS
    }
    keys = [item["key"] for item in SEED["answers"]]
    assert len(keys) == len(set(keys)) >= 50
    for lang in LANGS:
        assert sorted(texts[lang]) == sorted(keys), lang
        for key, item in texts[lang].items():
            assert item["label"] and item["text"] and item["questions"], (lang, key)
            assert len(item["label"]) <= 90
            assert len(item["facts"]) == len(texts["ru"][key]["facts"]), (lang, key)


def test_answers_link_to_existing_answers():
    keys = {item["key"] for item in SEED["answers"]}
    for item in SEED["answers"]:
        assert set(item["next"]) <= keys - {item["key"]}, item["key"]


def test_act_is_the_regulation_on_financial_support():
    """Постановление содержит несколько положений с одинаковыми номерами пунктов: нужно третье приложение."""
    assert "subsidiya, grant va ssudalar ajratish" in POINTS["1"]
    assert "Vasiylik kengashi majlis" not in SEED["act"]["text"]  # это положение об управлении Фондом
    assert {str(number) for number in range(1, 142)} <= POINTS.keys()
    anchors = SEED["act"]["anchors"]
    assert anchors.keys() == POINTS.keys()
    assert len(set(anchors.values())) == len(anchors)
    assert all(re.fullmatch(r"-\d{7}", anchor) for anchor in anchors.values())


@pytest.mark.parametrize("item", [i for i in SEED["answers"] if i["values"]["points"]], ids=lambda item: item["key"])
def test_numbers_in_answers_come_from_the_cited_clauses(item):
    cited = expand_points(item["values"]["points"], POINTS)
    listed = re.findall(r"\d+[⁰¹²³⁴⁵⁶⁷⁸⁹]*", item["values"]["points"])
    assert set(listed) <= set(cited)  # все названные пункты существуют
    known = uzbek_numbers(" ".join(POINTS[point] for point in cited)) | EXPLAINED.get(item["key"], set())
    for lang in LANGS:
        suffix = field_suffix(lang)
        text = item["values"][f"facts_{suffix}"] + " " + plain(item["values"][f"text_{suffix}"])
        text = re.sub(r"№\s?\d+|\b158\b|\b20\d\d\b|\b11(?=[ -](?:марта|March|mart|март))", " ", text)
        numbers = {int(number) for number in re.findall(r"\d+", text)}
        assert numbers <= known, (lang, numbers - known)


@pytest.mark.parametrize("lang", LANGS)
def test_every_answer_with_figures_has_a_legal_basis(lang):
    suffix = field_suffix(lang)
    pattern = re.compile(r"\d+ (?:БРВ|МРОТ|BCV|minimum wages?)|(?:BHMning|MHTEKMning|БҲМнинг|МҲТЭКМнинг) \d+")
    for item in SEED["answers"]:
        text = item["values"][f"facts_{suffix}"] + plain(item["values"][f"text_{suffix}"])
        if pattern.search(text) and item["key"] != "bhm":
            assert item["values"]["points"], item["key"]


def answer_text(item, lang: str) -> str:
    suffix = field_suffix(lang)
    return f"{item['values'][f'label_{suffix}']}\n{item['values'][f'facts_{suffix}']}\n" + plain(
        item["values"][f"text_{suffix}"]
    )


# Места, которые закон допускает понимать по-разному: помощник их не толкует, а отправляет к Фонду.
UNCLEAR = (
    "subsidy-coop",
    "subsidy-homeworkers",
    "grant",
    "subsidy-silk",
    "review-time",
    "bhm",
    "other-purpose",
)


@pytest.mark.parametrize("key", UNCLEAR)
def test_unclear_clauses_are_left_to_the_fund(key):
    item = next(item for item in SEED["answers"] if item["key"] == key)
    asks = {
        "uz-latn": r"Jamğarmadan aniqlaştiring",
        "uz-cyrl": r"Жамғармадан аниқлаштиринг",
        "ru": r"уточните (?:это |его )?у Фонда",
        "en": r"[Cc]heck (?:this )?with the Fund",
    }
    for lang in LANGS:
        assert re.search(asks[lang], answer_text(item, lang)), lang
    assert "operator" in item["next"]


@pytest.mark.parametrize(
    ("lang", "phrases"),
    [
        (
            "uz-latn",
            (
                "avtomatik",
                "30 foizgaça",
                "Jamğarma ustavi",
                "masalan, tikuv",
                "zarur bölsa joyiga",
                "reyestrsiz ham",
                "istalgan vaqt",
                "bitta istisno",
            ),
        ),
        (
            "uz-cyrl",
            (
                "автоматик",
                "30 фоизгача",
                "Жамғарма устави",
                "масалан, тикув",
                "зарур бўлса жойига",
                "реестрсиз ҳам",
                "исталган вақт",
                "битта истисно",
            ),
        ),
        (
            "ru",
            (
                "автоматическ",
                "До 30 %",
                "устав Фонда",
                "например, на швейную",
                "при необходимости приходит",
                "и без Социального",
                "в любое время",
                "Исключение одно",
            ),
        ),
        (
            "en",
            (
                "automatic",
                "Up to 30%",
                "Fund’s charter",
                "for example a sewing",
                "visits the site if needed",
                "does not require the Social",
                "at any time",
                "one exception",
            ),
        ),
    ],
)
def test_answers_do_not_say_more_than_the_law(lang, phrases):
    """Слова, которых в Положении нет или которые передавали его неточно."""
    text = "\n".join(answer_text(item, lang) for item in SEED["answers"])
    assert [phrase for phrase in phrases if phrase in text] == []


@pytest.mark.parametrize("lang", LANGS)
def test_soums_are_written_only_where_the_law_names_them(lang):
    """Остальные суммы в сумах считаются по БРВ и МРОТ из настроек, поэтому не устаревают в тексте."""
    pattern = re.compile(r"\b(?:сум(?:а|ов)?|söm\w*|сўм\w*|soums?)\b")
    assert {item["key"] for item in SEED["answers"] if pattern.search(answer_text(item, lang))} == {"subsidy-coop"}


def test_uzbek_latin_uses_the_new_letters():
    old = re.compile(r"[oOgG][ʻ‘’'`]|[sS][hH]|[cC][hH]|[wW]")
    for item in SEED["answers"]:
        assert not old.search(answer_text(item, "uz-latn")), item["key"]


@pytest.mark.parametrize("lang", LANGS)
def test_assistant_does_not_call_itself_artificial_intelligence(lang):
    says = {
        "uz-latn": "sunʼiy intellekt emasman",
        "uz-cyrl": "сунъий интеллект эмасман",
        "ru": "Я не искусственный интеллект",
        "en": "I am not artificial intelligence",
    }
    texts = {item["key"]: answer_text(item, lang) for item in SEED["answers"]}
    assert says[lang] in texts.pop("bot")
    assert not re.search("intelle[ck]t|интеллект|нейросет", " ".join(texts.values()), re.IGNORECASE)


# ---------- Загрузка ----------


def test_loading_again_changes_nothing(db):
    before = list(Answer.objects.order_by("key").values("key", "text_ru", "points", "sort_order"))
    links = {a.key: [link.target.key for link in a.links.all()] for a in Answer.objects.all()}
    assert len(before) == len(SEED["answers"])
    assert seeding.is_loaded()
    seeding.load()
    assert list(Answer.objects.order_by("key").values("key", "text_ru", "points", "sort_order")) == before
    assert {a.key: [link.target.key for link in a.links.all()] for a in Answer.objects.all()} == links


def test_staff_changes_survive_a_new_version(db):
    Answer.objects.filter(key="loan").update(text_ru="<p>Исправлено сотрудником</p>")
    Answer.objects.filter(key="grant").delete()
    Answer.objects.filter(key="who").update(live=False)
    LegalSource.objects.update(text="95. Yangi tahrir")
    AssistantSettings.objects.update(base_amount=500_000, amounts_since="2027-04-01")

    mark = ContentImport.objects.get(name=seeding.IMPORT_NAME)
    report = json.loads(mark.report)
    report["version"] = "прошлая"
    ContentImport.objects.filter(pk=mark.pk).update(report=json.dumps(report))
    assert not seeding.is_loaded()

    result = seeding.load()
    assert result["kept"] == 2 and result["created"] == 0
    assert Answer.objects.get(key="loan").text_ru == "<p>Исправлено сотрудником</p>"
    assert not Answer.objects.filter(key="grant").exists()  # удалённый ответ не возвращается
    assert Answer.objects.get(key="who").live is False
    assert LegalSource.objects.get().text == "95. Yangi tahrir"
    assert AssistantSettings.objects.get().base_amount == 500_000
    assert seeding.is_loaded()


def test_untouched_answers_are_updated(db, monkeypatch):
    seed = seeding.read_seed()
    next(item for item in seed["answers"] if item["key"] == "loan")["values"]["text_ru"] = "<p>Новая редакция</p>"
    seed["act"]["text"] += "\n142. Yangi band"
    monkeypatch.setattr(seeding, "read_seed", lambda: seed)
    assert seeding.load()["kept"] == 0
    assert Answer.objects.get(key="loan").text_ru == "<p>Новая редакция</p>"
    assert "142. Yangi band" in LegalSource.objects.get().text


def test_simple_markup_is_escaped():
    html = seeding.to_html(["Текст <script> и **жирный**", "- [ссылка](https://lex.uz/?a=1&b=2)", "1. Первый"])
    assert html == (
        "<p>Текст &lt;script&gt; и <b>жирный</b></p>"
        '<ul><li><a href="https://lex.uz/?a=1&amp;b=2">ссылка</a></li></ul><ol><li>Первый</li></ol>'
    )


def test_new_installation_links_pages_later(db, monkeypatch):
    """На новом сервере ответы загружаются раньше, чем создана структура сайта."""
    ContentImport.objects.filter(name=seeding.IMPORT_NAME).delete()
    Answer.objects.all().delete()
    with monkeypatch.context() as patch:
        patch.setattr(seeding, "_find_page", lambda path: None)
        seeding.load()
        assert not seeding.is_loaded()
    assert Answer.objects.get(key="loan").page is None
    seeding.load()
    assert seeding.is_loaded()
    assert Answer.objects.get(key="loan").page is not None
