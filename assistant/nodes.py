"""Экраны помощника: главное меню, ответы, разделы и страницы сайта, цитаты из закона.

У каждого экрана есть адрес:

    home              главное меню
    menu              разделы сайта
    a/<код>           готовый ответ
    law/<код>         текст пунктов, на которых основан ответ
    point/<акт>/<№>   текст одного пункта акта (его находит только поиск)
    p/<номер>         раздел или страница сайта
    p/<номер>/<пункт> вопрос, вид помощи, термин или регион на странице

Экран — словарь: ``node``, ``title``, ``blocks`` (см. content.py), ``buttons``.
Кнопка ведёт либо на другой экран (``node``), либо на адрес (``url``).
"""

import re

from django.utils.translation import get_language, gettext
from wagtail.models import Page

from core.languages import LANGUAGE_META
from core.models import SiteSettings
from core.templatetags.site_tags import ldate
from pages.models import LinkPage, PersonListPage, SectionPage
from pages.regions import REGIONS

from .amounts import Converter, amounts_may_change, money
from .content import (
    body_blocks,
    facts_block,
    html_blocks,
    item_blocks,
    limit_blocks,
    split_items,
    text_block,
)
from .models import Answer, AssistantSettings, LegalSource
from .textnorm import LIGHT, tokens

LATEST = 5
MAX_BUTTONS = 14
PEOPLE_INLINE = 6
QUOTE_POINTS = 3
QUOTE_LIMIT = 1600

TRANSLATED = ("ru", "en")  # акты опубликованы на узбекском, эти тексты — наш перевод

SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
POINT_LINE = re.compile(rf"^(\d+[{SUPERSCRIPTS}]*)\. ?")
POINT = re.compile(rf"\d+[{SUPERSCRIPTS}]*")


class NodeNotFoundError(Exception):
    pass


def button(label: str, node: str = "", url: str = "", icon: str = "", style: str = "") -> dict:
    result = {"label": label}
    for name, value in (("node", node), ("url", url), ("icon", icon), ("style", style)):
        if value:
            result[name] = value
    return result


def site_button() -> dict:
    return button(gettext("Website sections"), node="menu", icon="grip")


def operator_button(options: AssistantSettings) -> list[dict]:
    if not options.operator_url:
        return []
    return [button(gettext("Message an operator"), url=options.operator_url, icon="telegram", style="primary")]


# ---------- Готовые ответы ----------


def live_answers():
    return Answer.objects.filter(live=True)


def _answer(key: str) -> Answer:
    answer = live_answers().select_related("source").filter(key=key).first()
    if answer is None or not answer.label:
        raise NodeNotFoundError(key)
    return answer


def answer_buttons(answers) -> list[dict]:
    return [button(a.label, node=f"a/{a.key}", icon=a.icon) for a in answers if a.live and a.label]


def _translated_page(page: Page | None) -> Page | None:
    """Опубликованный перевод страницы на активный язык (или None)."""
    if page is None:
        return None
    return (
        page.get_translations(inclusive=True)
        .filter(locale__language_code=get_language())
        .live()
        .public()
        .specific()
        .first()
    )


def _attached(answer: Answer, options: AssistantSettings) -> tuple[list[dict], list[dict]]:
    """Сведения, которые добавляются к ответу автоматически: (блоки, кнопки)."""
    if answer.attach == "operator":
        return [], operator_button(options)
    if answer.attach == "contacts":
        return contact_blocks(), operator_button(options)
    if answer.attach == "anticorruption":
        from antikor.models import TelegramBotSettings

        url = TelegramBotSettings.load().bot_url
        label = gettext("Anti-corruption Telegram bot")
        return [], [button(label, url=url, icon="shield", style="primary")] if url else []
    if answer.attach == "amounts":
        lang, facts = get_language(), []
        if options.base_amount:
            facts.append({"name": gettext("BCV"), "value": money(options.base_amount, lang)})
        if options.min_wage:
            facts.append({"name": gettext("Minimum wage"), "value": money(options.min_wage, lang)})
        if facts and options.amounts_since:
            facts.append({"name": gettext("In force since"), "value": ldate(options.amounts_since)})
        blocks = [{"type": "facts", "items": facts}, {"type": "note", "text": amounts_may_change()}] if facts else []
        if facts and options.amounts_url:
            blocks.append({"type": "link", "label": gettext("Source document"), "url": options.amounts_url})
        return blocks, []
    return [], []


def contact_blocks() -> list[dict]:
    site = SiteSettings.load()

    def phone(value):
        return "tel:" + re.sub(r"[^\d+]", "", value)

    facts = [
        (gettext("Hotline"), site.trust_phone, phone(site.trust_phone)),
        (gettext("Phone"), site.phone if site.phone != site.trust_phone else "", phone(site.phone)),
        (gettext("Email"), site.email, f"mailto:{site.email}"),
        (gettext("Address"), site.address, site.map_link),
        (gettext("Working hours"), site.working_hours, ""),
    ]
    items = [
        {
            "name": name,
            "value": "\n".join(line.strip() for line in value.splitlines() if line.strip()),
            **({"href": href} if href else {}),
        }
        for name, value, href in facts
        if value
    ]
    return [{"type": "facts", "items": items}] if items else []


def law_url(source, point: str = "") -> str:
    """Ссылка на акт (на языке посетителя) и, если известно, на конкретный пункт."""
    section = {"ru": "ru", "en": "en"}.get(get_language(), "uz")
    url = source.url.replace("https://lex.uz/docs/", f"https://lex.uz/{section}/docs/")
    anchor = source.anchors.get(point) if point else None
    return f"{url}#{anchor}" if anchor else url


def _law_block(answer: Answer) -> list[dict]:
    source = answer.source
    if source is None or not source.title:
        return []
    first = POINT.search(answer.points)
    block = {"type": "law", "title": source.title, "url": law_url(source, first.group() if first else "")}
    if answer.points:
        block["points"] = gettext("Clauses: %(points)s") % {"points": answer.points}
        if quotable_points(answer)[1]:
            block["node"] = f"law/{answer.key}"
    notes = []
    if source.edition_date:
        notes.append(gettext("Version of %(date)s") % {"date": ldate(source.edition_date)})
    if source.checked_at:
        notes.append(gettext("checked on %(date)s") % {"date": ldate(source.checked_at)})
    if get_language() in TRANSLATED:
        notes.append(gettext("unofficial translation"))
    if notes:
        block["note"] = ", ".join(notes)
    return [block]


def answer_node(key: str) -> dict:
    answer = _answer(key)
    options = AssistantSettings.load()
    converter = Converter(options, get_language())
    blocks = converter.blocks([*facts_block(answer.value("facts")), *html_blocks(answer.value("text"))])
    extra_blocks, extra_buttons = _attached(answer, options)
    note = [] if answer.attach == "amounts" else converter.note()  # величины уже перечислены в ответе
    blocks += [*extra_blocks, *note, *_law_block(answer)]
    page = _translated_page(answer.page)
    if isinstance(page, PersonListPage):
        extra_buttons += _region_buttons(page)
    if page is not None:
        label = gettext("More on the page “%(title)s”") % {"title": page.title}
        blocks.append({"type": "link", "label": label, "url": page.url, "icon": "arrow-right"})
    targets = [link.target for link in answer.links.select_related("target")]
    node = {
        "node": f"a/{answer.key}",
        "title": answer.label,
        "blocks": blocks,
        "buttons": [*extra_buttons, *answer_buttons(targets)],
    }
    if answer.source_id:
        node["rate"] = answer.key  # спросить, помог ли ответ
    return node


# ---------- Цитаты из закона ----------


def split_points(text: str) -> dict[str, str]:
    """Текст акта → {номер пункта: текст пункта со всеми его абзацами}."""
    points: dict[str, str] = {}
    current = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("## "):
            current = None
            continue
        if (match := POINT_LINE.match(line)) and match.group(1) not in points:
            current = match.group(1)
            points[current] = line
        elif current:
            points[current] += "\n" + line
    return points


def _value(point: str) -> tuple[int, int]:
    digits = point.rstrip(SUPERSCRIPTS)
    upper = "".join(str(SUPERSCRIPTS.index(char)) for char in point[len(digits) :])
    return int(digits), int(upper or 0)


def expand_points(spec: str, known) -> list[str]:
    """«2, 95–97» → ["2", "95", "96", "97"] — только существующие пункты, по порядку перечисления."""
    result = []
    for part in spec.split(","):
        ends = POINT.findall(part)
        if not ends:
            continue
        low, high = _value(ends[0]), _value(ends[-1])
        result += [point for point in known if low <= _value(point) <= high and point not in result]
    return result


def _own_definitions(text: str, answer: Answer) -> str:
    """Из пункта с перечнем терминов («ssuda — …») оставляет термины, о которых этот ответ."""
    first, *lines = text.splitlines()
    topic = set(tokens(answer.label_uz_latn, "uz-latn")) - LIGHT
    own = [line for line in lines if " — " in line and topic & set(tokens(line.split(" — ")[0], "uz-latn"))]
    return "\n".join([first, *own]) if own else ""


def quotable_points(answer: Answer) -> tuple[dict[str, str], list[str]]:
    """Тексты пунктов акта и номера тех, которые можно показать цитатой."""
    source = answer.source
    if source is None or not source.text or not answer.points:
        return {}, []
    texts = split_points(source.text)
    points = expand_points(answer.points, texts)
    for point in points:
        if len(texts[point]) > QUOTE_LIMIT and texts[point].count(" — ") > 2:
            texts[point] = _own_definitions(texts[point], answer)
    return texts, [point for point in points if 0 < len(texts[point]) <= QUOTE_LIMIT]


def quote_blocks(source, texts: dict[str, str], points: list[str]) -> tuple[list[dict], bool]:
    blocks, used = [], 0
    for point in points[:QUOTE_POINTS]:
        text = texts[point]
        if blocks and used + len(text) > QUOTE_LIMIT:
            break
        used += len(text)
        blocks.append({"type": "quote", "text": text, "url": law_url(source, point), "lang": "uz-Latn"})
    return blocks, len(blocks) < len(points)


def law_node(key: str) -> dict:
    answer = _answer(key)
    source = answer.source
    texts, points = quotable_points(answer)
    if not points:
        raise NodeNotFoundError(key)
    blocks, more = quote_blocks(source, texts, points)
    back = [button(answer.label, node=f"a/{answer.key}", icon="arrow-left")]
    return _quote_node(f"law/{answer.key}", source, blocks, law_url(source, points[0]), more, back)


def _quote_node(node: str, source, blocks: list[dict], url: str, more: bool, buttons: list[dict]) -> dict:
    if get_language() in TRANSLATED:
        text = gettext("The official text on lex.uz is published in Uzbek. Below is the original wording.")
        blocks = [{"type": "note", "text": text}, *blocks]
    label = gettext("All clauses on lex.uz") if more else gettext("Open on lex.uz")
    return {
        "node": node,
        "title": gettext("Text of the law"),
        "blocks": [text_block(source.title), *blocks, {"type": "link", "label": label, "url": url, "icon": "external"}],
        "buttons": buttons,
    }


def point_node(key: str, point: str) -> dict:
    source = LegalSource.objects.filter(key=key).first()
    texts = split_points(source.text) if source else {}
    if point not in texts:
        raise NodeNotFoundError(point)
    blocks, _more = quote_blocks(source, texts, [point])
    return _quote_node(f"point/{key}/{point}", source, blocks, law_url(source, point), False, [])


# ---------- Страницы сайта ----------


def _home_page() -> Page | None:
    from home.models import HomePage

    return HomePage.objects.live().filter(locale__language_code=get_language()).order_by("path").first()


def public_pages():
    """Опубликованные страницы активного языка, доступные всем."""
    home = _home_page()
    if home is None:
        return Page.objects.none()
    return Page.objects.live().public().descendant_of(home)


def _menu_children(page: Page) -> list[Page]:
    return list(page.get_children().live().public().in_menu().specific())


def _page_buttons(pages: list[Page]) -> list[dict]:
    result = []
    for page in pages:
        icon = getattr(page, "icon", "") or ""
        if isinstance(page, LinkPage):
            result.append(button(page.title, url=page.link_url, icon="external"))
        else:
            result.append(button(page.title, node=f"p/{page.pk}", icon=icon))
    return result


def menu_node() -> dict:
    home = _home_page()
    if home is None:
        raise NodeNotFoundError("menu")
    return {
        "node": "menu",
        "title": gettext("Website sections"),
        "blocks": [text_block(gettext("Choose a section of the website."))],
        "buttons": _page_buttons(_menu_children(home)),
        "layout": "tiles",
    }


def _person_blocks(people) -> list[dict]:
    blocks = []
    for person in people:
        facts = [{"name": person.position, "value": person.full_name}]
        if person.phone:
            href = "tel:" + re.sub(r"[^\d+]", "", person.phone)
            facts.append({"name": gettext("Phone"), "value": person.phone, "href": href})
        if person.email:
            facts.append({"name": gettext("Email"), "value": person.email, "href": f"mailto:{person.email}"})
        if person.reception:
            facts.append({"name": gettext("Reception days"), "value": person.reception})
        blocks.append({"type": "facts", "items": facts})
    return blocks


def _region_name(code: str) -> str:
    region = next((region for region in REGIONS if region.code == code), None)
    return region.name(get_language()) if region else code


def _region_buttons(page: PersonListPage) -> list[dict]:
    regions = [code for code in dict.fromkeys(page.people.values_list("region", flat=True)) if code]
    return [button(_region_name(code), node=f"p/{page.pk}/r-{code}", icon="map-pin") for code in regions]


def _people(page: PersonListPage, blocks: list[dict]) -> list[dict]:
    """Сотрудники: немногих показываем сразу, представителей в регионах — кнопками."""
    if buttons := _region_buttons(page):
        blocks.append(text_block(gettext("Choose your region.")))
        return buttons
    blocks += _person_blocks(page.people.all()[:PEOPLE_INLINE])
    return []


def page_node(pk: int, item_id: str = "") -> dict:
    page = public_pages().filter(pk=pk).specific().first()
    if page is None or isinstance(page, LinkPage):
        raise NodeNotFoundError(pk)
    if item_id:
        return _page_item_node(page, item_id)

    blocks: list[dict] = []
    buttons: list[dict] = []
    intro = getattr(page, "intro", "")
    if intro:
        blocks.append(text_block(intro))
    if isinstance(page, PersonListPage):
        buttons += _people(page, blocks)
    if page.specific_class.__name__ == "ContactPage":
        blocks += contact_blocks()
        buttons += operator_button(AssistantSettings.load())
    body = getattr(page, "body", None)
    content, more = limit_blocks(body_blocks(body, page_url=lambda target: target.url or ""))
    blocks += content
    items = [item for item in split_items(body) if item["kind"] != "definitions" or item["glossary"]]
    buttons += [button(i["title"], node=f"p/{page.pk}/{i['id']}", icon="") for i in items[:MAX_BUTTONS]]
    more = more or len(items) > MAX_BUTTONS

    children = _menu_children(page)
    if isinstance(page, SectionPage) or children:
        buttons += _page_buttons(children)
    else:
        latest = page.get_children().live().public().order_by("-first_published_at", "-pk")[:LATEST]
        buttons += [button(child.title, url=child.url, icon="arrow-right") for child in latest]
    if not blocks:
        text = gettext("Choose a topic.") if buttons else gettext("There is no information in this section yet.")
        blocks.append(text_block(text))
    label = gettext("Read in full on the website") if more else gettext("Open the page on the website")
    blocks.append({"type": "link", "label": label, "url": page.url, "icon": "arrow-right"})
    return {"node": f"p/{page.pk}", "title": page.title, "blocks": blocks, "buttons": buttons}


def _page_item_node(page: Page, item_id: str) -> dict:
    back = button(page.title, node=f"p/{page.pk}", icon="arrow-left")
    options = AssistantSettings.load()
    if item_id.startswith("r-") and isinstance(page, PersonListPage):
        people = list(page.people.filter(region=item_id[2:]))
        if not people:
            raise NodeNotFoundError(item_id)
        title, blocks = _region_name(item_id[2:]), _person_blocks(people)
    else:
        item = next((i for i in split_items(getattr(page, "body", None)) if i["id"] == item_id), None)
        if item is None:
            raise NodeNotFoundError(item_id)
        converter = Converter(options, get_language())
        content, _more = limit_blocks(item_blocks(item))
        title, blocks = item["title"], [*converter.blocks(content), *converter.note()]
    label = gettext("Open the page on the website")
    blocks.append({"type": "link", "label": label, "url": page.url, "icon": "arrow-right"})
    return {"node": f"p/{page.pk}/{item_id}", "title": title, "blocks": blocks, "buttons": [back]}


# ---------- Главное меню ----------


def home_node(page_id: int | None = None) -> dict:
    """Приветствие и темы. Если помощника открыли на странице, о которой есть ответы, — сначала они."""
    options = AssistantSettings.load()
    topics = list(live_answers().filter(on_home=True))
    node = {
        "node": "home",
        "title": options.name,
        "blocks": [text_block(options.greeting)] if options.greeting else [],
        "buttons": [*answer_buttons(topics), site_button()],
        "layout": "tiles",
    }
    if page_id:
        page = public_pages().filter(pk=page_id).first()
        if page is not None:
            related = live_answers().filter(page__translation_key=page.translation_key, on_home=False)
            if hints := answer_buttons(related[:4]):
                node["hints"] = {
                    "title": gettext("Questions about “%(title)s”") % {"title": page.title},
                    "buttons": hints,
                }
    return node


def build(node: str) -> dict:
    """Экран по его адресу. Неизвестный или скрытый экран — ``NodeNotFoundError``."""
    if get_language() not in LANGUAGE_META:
        raise NodeNotFoundError(node)
    kind, _, rest = node.partition("/")
    if node == "home":
        return home_node()
    if node == "menu":
        return menu_node()
    if kind == "a" and rest:
        return answer_node(rest)
    if kind == "law" and rest:
        return law_node(rest)
    if kind == "point" and rest.count("/") == 1:
        return point_node(*rest.split("/"))
    if kind == "p":
        number, _, item_id = rest.partition("/")
        if number.isdecimal() and len(number) < 10:
            return page_node(int(number), item_id)
    raise NodeNotFoundError(node)
