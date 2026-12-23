"""Поиск ответа на вопрос, написанный своими словами. Работает внутри сайта, без внешних сервисов.

Вопрос сравнивается с тем, как об этом обычно спрашивают (поле «Как об этом спрашивают»),
и с текстом ответов, затем — со страницами сайта и пунктами закона. Если уверенного
совпадения нет, помощник не угадывает: предлагает близкие темы или оператора.

Указатель строится из базы один раз и хранится в памяти процесса; после любой правки
содержимого (новая версия в ``core.pagecache``) он строится заново.
"""

import math
import re
import threading
from collections import Counter
from dataclasses import dataclass, field

from django.utils import translation

from core.languages import LANGUAGE_META
from core.pagecache import current_version
from pages.models import PersonListPage
from pages.regions import REGIONS

from . import textnorm
from .content import block_text, body_blocks, item_blocks, plain, split_items
from .models import Answer, LegalSource
from .nodes import public_pages, split_points

# Насколько совпадение должно быть уверенным (от 0 до 1).
SURE = 0.66  # показать ответ
LIKELY = 0.5  # показать ответ, если остальные подходят заметно хуже
LEAD = 0.12  # …на столько
COVERED = 0.55  # …и узнана хотя бы такая доля слов
SURE_TYPO = 0.75  # все слова по теме узнаны только с опечатками: нужна большая доля совпавших
SURE_PAGE = 0.72  # показать страницу сайта
SURE_LAW = 0.8  # показать цитату закона
MAYBE = 0.4  # предложить как похожую тему
SAME_LANGUAGE_BONUS = 0.04
NATIVE_BONUS = 0.25  # все слова вопроса — из этого языка
TITLE_BONUS = 0.03  # совпало само название ответа, а не подсказка
SUGGESTIONS = 4
SIMILAR = 3
REGIONS_NODE = "a/regions"  # ответ «Представители в регионах»

LIGHT_WEIGHT = 0.35  # вес вопросительных слов
TYPO = 0.85  # вес слова, узнанного с опечаткой

LANGS = tuple(LANGUAGE_META)
UZBEK = ("uz-latn", "uz-cyrl")


@dataclass
class Entry:
    node: str
    title: str
    kind: str  # answer, page, law
    phrases: list[frozenset]
    bag: frozenset
    small_talk: bool = False


@dataclass
class Match:
    score: float  # общая оценка
    covered: float  # какая доля вопроса нашлась в тексте
    told: int  # сколько слов по теме (не «как» и «сколько») совпало точно
    entry: Entry


@dataclass
class Found:
    outcome: str
    lang: str
    nodes: list[str] = field(default_factory=list)
    score: float = 0.0
    similar: list[str] = field(default_factory=list)  # другие подходящие темы — кнопками под ответом


class LanguageIndex:
    """Ответы, страницы и пункты закона на одном языке."""

    def __init__(self, lang: str, entries: list[Entry], own_words: frozenset[str] = frozenset(), exact=None):
        self.entries = entries
        self.exact: dict[str, str] = exact or {}  # вопрос слово в слово → адрес ответа
        self.own_words = own_words | textnorm.FILLERS_BY_FAMILY[textnorm.family(lang)]
        frequency = Counter()
        for entry in entries:
            if entry.kind == "answer":
                frequency.update(entry.bag)
        total = max(sum(1 for entry in entries if entry.kind == "answer"), 1)
        self.weights = {
            word: (math.log(1 + total / count)) * (LIGHT_WEIGHT if word in textnorm.LIGHT else 1)
            for word, count in frequency.items()
        }
        self.unknown = math.log(1 + total)
        # Слова, с которыми сравниваем опечатки: {написание: слово указателя}
        self.vocabulary = {word: word for entry in entries for word in entry.bag}
        for form, word in textnorm.SYNONYMS[textnorm.family(lang)].items():
            if word in self.vocabulary:
                self.vocabulary.setdefault(form, word)

    def nativeness(self, words: list[str]) -> float:
        """Доля слов вопроса, которые встречаются в текстах на этом языке."""
        return sum(word in self.own_words for word in words) / max(len(words), 1)

    def weight(self, word: str) -> float:
        if word in textnorm.LIGHT:
            return self.weights.get(word, self.unknown * LIGHT_WEIGHT)
        return self.weights.get(word, self.unknown)

    def recognise(self, word: str) -> tuple[str, float]:
        """Слово указателя, похожее на слово вопроса (опечатка, непривычное окончание)."""
        if word in self.vocabulary or word.isdigit() or len(word) < 5:
            return self.vocabulary.get(word, word), 1.0
        limit = 1 if len(word) < 9 else 2
        best = None
        for form, known in self.vocabulary.items():
            if len(form) < 4 or abs(len(form) - len(word)) > 3:
                continue
            if form.startswith(word) or word.startswith(form):
                distance = 0.5 + abs(len(form) - len(word)) / 10
            else:
                distance = textnorm.edit_distance(word, form, limit)
                if distance > limit:
                    continue
            key = (distance, -self.weights.get(known, 0), known)
            if best is None or key < best:
                best = key
        return (best[2], TYPO) if best else (word, 1.0)

    def search(self, words: list[str]) -> list[Match]:
        query: dict[str, tuple[float, float]] = {}
        for word in dict.fromkeys(words):
            known, similarity = self.recognise(word)
            query[known] = (self.weight(known), max(similarity, query.get(known, (0, 0))[1]))
        total = sum(weight for weight, _ in query.values())
        if not total:
            return []
        result = []
        for entry in self.entries:
            shared = entry.bag & query.keys()
            if not shared:
                continue
            covered = sum(query[word][0] * query[word][1] for word in shared) / total
            best = 0.0
            for number, phrase in enumerate(entry.phrases):
                common = phrase & shared
                if common:
                    asked = sum(query[word][0] * query[word][1] for word in common) / total
                    said = sum(query[word][0] for word in common) / sum(self.weight(word) for word in phrase)
                    best = max(best, 0.62 * asked + 0.38 * said + (0 if number else TITLE_BONUS))
            told = sum(1 for word in shared if word not in textnorm.QUESTION_WORDS and query[word][1] == 1)
            result.append(Match(0.75 * best + 0.25 * covered, covered, told, entry))
        result.sort(key=lambda match: (-match.score, -match.covered, match.entry.node))
        return result


def _entry(lang: str, node: str, title: str, kind: str, phrases: list[str], text: str, small_talk=False) -> Entry:
    sets = [frozenset(textnorm.tokens(phrase, lang)) for phrase in phrases]
    sets = [phrase for phrase in sets if phrase]
    return Entry(node, title, kind, sets, frozenset(textnorm.tokens(text, lang)).union(*sets), small_talk)


SMALL_TALK = frozenset({"hello", "thanks"})
GREETINGS = frozenset(textnorm.fold(word) for word in ("здравствуйте", "спасибо"))


def _answer_entries(lang: str) -> list[Entry]:
    entries = []
    for answer in Answer.objects.filter(live=True):
        label = answer.value("label", lang)
        if not label:
            continue
        questions = answer.value("questions", lang).splitlines()
        text = f"{answer.value('facts', lang)} {plain(answer.value('text', lang))}"
        node = f"a/{answer.key}"
        entries.append(_entry(lang, node, label, "answer", [label, *questions], text, answer.key in SMALL_TALK))
    return entries


def _exact_questions(lang: str) -> dict[str, str]:
    """Названия ответов и вопросы из поля «Как об этом спрашивают»: по ним ответ находится всегда."""
    answers = [answer for answer in Answer.objects.filter(live=True) if answer.value("label", lang)]
    result: dict[str, str] = {}
    for split in (textnorm.raw_words, textnorm.words):  # сначала дословно, затем без слов-пустышек
        for name in ("label", "questions"):
            for answer in answers:
                for phrase in answer.value(name, lang).splitlines():
                    if words := split(phrase):
                        result.setdefault(" ".join(words), f"a/{answer.key}")
    return result


def _own_words(lang: str) -> frozenset[str]:
    """Слова, которые встречаются в ответах на этом языке: по ним узнаём язык вопроса."""
    result: set[str] = set()
    for answer in Answer.objects.filter(live=True):
        for name in ("label", "questions", "facts", "text"):
            result.update(textnorm.raw_words(plain(answer.value(name, lang))))
    return frozenset(result)


def _page_entries(lang: str) -> list[Entry]:
    entries = []
    with translation.override(lang):
        for page in public_pages().filter(depth__gt=3).specific():
            if not hasattr(page, "intro"):
                continue
            body = getattr(page, "body", None)
            text = " ".join(block_text(block) for block in body_blocks(body))
            entries.append(_entry(lang, f"p/{page.pk}", page.title, "page", [page.title], f"{page.intro} {text}"))
            for item in split_items(body):
                content = " ".join(block_text(block) for block in item_blocks(item))
                node = f"p/{page.pk}/{item['id']}"
                entries.append(_entry(lang, node, item["title"], "page", [item["title"]], content))
    return entries


def _law_entries(lang: str) -> list[Entry]:
    entries = []
    for source in LegalSource.objects.exclude(text=""):
        for number, text in split_points(source.text).items():
            entries.append(_entry(lang, f"point/{source.key}/{number}", number, "law", [], text))
    return entries


class Index:
    def __init__(self):
        self.languages = {}
        for lang in LANGS:
            entries = _answer_entries(lang) + _page_entries(lang)
            if lang in UZBEK:  # официальный текст закона — на узбекском
                entries += _law_entries(lang)
            self.languages[lang] = LanguageIndex(lang, entries, _own_words(lang), _exact_questions(lang))


_lock = threading.Lock()
_state: dict = {"version": None, "index": None}


def get_index() -> Index:
    version = current_version()
    if _state["version"] != version:
        with _lock:
            if _state["version"] != version:
                _state["index"] = Index()
                _state["version"] = version
    return _state["index"]


def possible_languages(text: str, page_lang: str) -> list[str]:
    """Языки, на которых может быть написан вопрос: язык страницы — первым."""
    if textnorm.UZBEK_CYRILLIC_RE.search(text):
        return ["uz-cyrl"]
    if textnorm.CYRILLIC_RE.search(text):
        langs = ["ru", "uz-cyrl"]
    else:
        langs = ["uz-latn", "en", "ru"]  # русский вопрос латиницей тоже встречается
    return sorted(langs, key=lambda lang: lang != page_lang)


def _is_sure(answers: list[Match]) -> bool:
    """Ответ можно показать: совпадение полное или другие ответы подходят заметно хуже."""
    first = answers[0]
    if first.score >= SURE:
        return first.told > 0 or first.covered >= SURE_TYPO
    second = answers[1].score if len(answers) > 1 else 0
    return first.score >= LIKELY and first.covered >= COVERED and first.told > 0 and first.score - second >= LEAD


def _is_close(match: Match) -> bool:
    """Тему стоит предложить: совпало слово по теме, а не только «как» или похожая опечатка."""
    return match.score >= MAYBE and not match.entry.small_talk and (match.told > 0 or match.covered >= SURE)


def question_words(text: str, lang: str) -> list[str]:
    """Слова вопроса. Приветствие перед вопросом («Здравствуйте, как…») не учитываем."""
    words = textnorm.tokens(text, lang)
    return [word for word in words if word not in GREETINGS] or words


def _answer(text: str, lang: str, node: str, score: float, answers: list[Match]) -> Found:
    if node[2:] in SMALL_TALK:
        return Found("answer", lang, [node], score)
    similar = [match.entry.node for match in answers if _is_close(match) and match.entry.node != node][:SIMILAR]
    if node == REGIONS_NODE and (region := region_node(text, lang)):
        return Found("page", lang, [region], score)
    return Found("answer", lang, [node], score, similar)


def ask(text: str, page_lang: str) -> Found:
    """Находит ответ. Язык ответа — язык вопроса, если он узнан, иначе язык страницы."""
    index = get_index()
    for asked in (" ".join(textnorm.raw_words(text)), " ".join(textnorm.words(text))):
        for lang in possible_languages(text, page_lang):
            if node := index.languages[lang].exact.get(asked):
                found = index.languages[lang].search(question_words(text, lang))
                return _answer(text, lang, node, 1.0, [match for match in found if match.entry.kind == "answer"])

    results = {}
    for lang in possible_languages(text, page_lang):
        words = question_words(text, lang)
        if textnorm.QUESTION_WORDS.issuperset(words):  # «а как?» — непонятно, о чём
            continue
        found = index.languages[lang].search(words)
        if found:
            bonus = SAME_LANGUAGE_BONUS if lang == page_lang else 0
            bonus += NATIVE_BONUS * index.languages[lang].nativeness(textnorm.raw_words(text))
            results[lang] = (found[0].score + bonus, found)
    if not results:
        return Found("none", page_lang)
    lang = max(results, key=lambda code: results[code][0])
    found = results[lang][1]

    answers = [match for match in found if match.entry.kind == "answer"]
    pages = [match for match in found if match.entry.kind == "page"]
    laws = [match for match in found if match.entry.kind == "law"]
    close = [match.entry.node for match in answers if _is_close(match)]
    if answers and _is_sure(answers):
        return _answer(text, lang, answers[0].entry.node, answers[0].score, answers)
    if pages and pages[0].score >= SURE_PAGE:
        return Found("page", lang, [pages[0].entry.node], pages[0].score, close[:SIMILAR])
    if close:
        return Found("suggest", lang, close[:SUGGESTIONS], answers[0].score)
    if laws and laws[0].covered >= SURE_LAW and laws[0].told >= 3:
        return Found("law", lang, [laws[0].entry.node], laws[0].covered)
    return Found("none", page_lang, [], found[0].score)


def _region_prefixes(region) -> tuple[str, ...]:
    """Начала названия региона на всех языках: «buhar», «buhor» — узнают слово с любым окончанием."""
    return tuple({textnorm.fold(name).split(" ")[0].split("-")[0].rstrip("aeiouy") for name in region.short.values()})


def region_node(text: str, lang: str) -> str:
    """Экран «представитель в регионе», если в вопросе назван регион («Кто представитель в Бухаре?»)."""
    asked = textnorm.words(text)
    regions = [region for region in REGIONS if any(word.startswith(_region_prefixes(region)) for word in asked)]
    if len(regions) != 1:  # «Ташкент» — это и город, и область: пусть посетитель выберет сам
        return ""
    code = regions[0].code
    with translation.override(lang):
        pages = public_pages().type(PersonListPage).specific()
        page = next((page for page in pages if page.people.filter(region=code).exists()), None)
    return f"p/{page.pk}/r-{code}" if page else ""


PERSONAL_PATTERNS = (
    re.compile(r"(?<!\d)(?:\d[ \-]?){13,18}\d(?!\d)"),  # ПИНФЛ (14 цифр), номер карты (16)
    re.compile(r"\b[A-ZА-Я]{2}\s?№?\s?\d{7}\b", re.IGNORECASE),  # серия и номер паспорта
    re.compile(r"(?<!\d)\+?998[\s\-()]*(?:\d[\s\-()]*){9}(?!\d)"),  # телефон
    re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.IGNORECASE),  # почта
)


def has_personal_data(text: str) -> bool:
    return any(pattern.search(text) for pattern in PERSONAL_PATTERNS)
