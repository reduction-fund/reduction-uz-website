"""Шаблонные теги: меню, хлебные крошки, переключатель языков, даты."""

import datetime
import re

from django import template
from django.conf import settings
from django.urls import reverse, translate_url
from django.utils import translation
from wagtail.models import Locale, Page, Site

from core.languages import LANGUAGE_META

register = template.Library()

MONTHS = {
    "uz-latn": [
        "yanvar",
        "fevral",
        "mart",
        "aprel",
        "may",
        "iyun",
        "iyul",
        "avgust",
        "sentabr",
        "oktabr",
        "noyabr",
        "dekabr",
    ],
    "uz-cyrl": [
        "январ",
        "феврал",
        "март",
        "апрел",
        "май",
        "июн",
        "июл",
        "август",
        "сентябр",
        "октябр",
        "ноябр",
        "декабр",
    ],
    "ru": [
        "января",
        "февраля",
        "марта",
        "апреля",
        "мая",
        "июня",
        "июля",
        "августа",
        "сентября",
        "октября",
        "ноября",
        "декабря",
    ],
    "en": [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ],
}


@register.filter
def ldate(value, with_time=False):
    """Дата с названием месяца на активном языке: «16 dekabr 2026»."""
    if not value:
        return ""
    if isinstance(value, datetime.datetime):
        from django.utils import timezone

        if timezone.is_aware(value):
            value = timezone.localtime(value)
    lang = (translation.get_language() or "").lower()
    months = MONTHS.get(lang, MONTHS["en"])
    text = f"{value.day} {months[value.month - 1]} {value.year}"
    if with_time and isinstance(value, datetime.datetime):
        text += f", {value:%H:%M}"
    return text


@register.filter(expects_localtime=True)
def isotime(value):
    """Дата и время для <time datetime="…">: стандарт HTML не допускает микросекунд."""
    if not value:
        return ""
    return value.isoformat(timespec="seconds") if isinstance(value, datetime.datetime) else value.isoformat()


@register.filter
def lmonth(value):
    """Месяц и год на активном языке: «dekabr 2026» (для календаря событий)."""
    if not value:
        return ""
    if isinstance(value, datetime.datetime):
        from django.utils import timezone

        if timezone.is_aware(value):
            value = timezone.localtime(value)
    months = MONTHS.get((translation.get_language() or "").lower(), MONTHS["en"])
    return f"{months[value.month - 1]} {value.year}"


def _site_root(request):
    site = Site.find_for_request(request) if request else None
    if site is None:
        site = Site.objects.filter(is_default_site=True).select_related("root_page").first()
    return site.root_page if site else None


@register.simple_tag(takes_context=True)
def locale_home(context):
    """Главная страница на активном языке (или None). Ищется один раз за запрос."""
    request = context.get("request")
    language = translation.get_language()
    cached = getattr(request, "_site_locale_home", None)
    if cached is not None and cached[0] == language:
        return cached[1]
    root = _site_root(request)
    home = None
    if root is not None:
        home = root.specific.get_translation_or_none(Locale.get_active())
        if home is not None and not home.live:
            home = None
    if request is not None:
        request._site_locale_home = (language, home)
    return home


def _menu_tree(context):
    """Разделы меню с подразделами: (главная, [(раздел, [подразделы])]).

    Главное меню и карта сайта в подвале показывают одно и то же дерево, поэтому
    оно строится один раз на запрос и несколькими запросами к базе, а не двумя
    запросами на каждый раздел.
    """
    request = context.get("request")
    home = locale_home(context)
    if home is None:
        return None, []
    cached = getattr(request, "_site_menu_tree", None)
    if cached is not None and cached[0] == home.pk:
        return home, cached[1]
    pages = list(
        Page.objects.live()
        .public()
        .in_menu()
        .filter(path__startswith=home.path, depth__in=(home.depth + 1, home.depth + 2))
        .order_by("path")
        .defer_streamfields()
        .specific()
    )
    sections = [p for p in pages if p.depth == home.depth + 1]
    children = {section.path: [] for section in sections}
    for p in pages:
        parent_path = p.path[: -Page.steplen]
        if p.depth == home.depth + 2 and parent_path in children:
            children[parent_path].append(p)
    tree = [(section, children[section.path]) for section in sections]
    if request is not None:
        request._site_menu_tree = (home.pk, tree)
    return home, tree


@register.inclusion_tag("includes/main_menu.html", takes_context=True)
def main_menu(context):
    home, tree = _menu_tree(context)
    current = context.get("page")
    current_path = getattr(current, "path", "")
    items = [
        {"page": section, "children": children, "active": bool(current_path.startswith(section.path))}
        for section, children in tree
    ]
    return {"home": home, "items": items, "request": context.get("request"), "page": current}


@register.simple_tag(takes_context=True)
def sitemap_sections(context):
    """Разделы меню с подразделами — для карты сайта в подвале."""
    return [{"page": section, "children": children} for section, children in _menu_tree(context)[1]]


@register.simple_tag(takes_context=True)
def breadcrumbs(context):
    page = context.get("page")
    if page is None or not hasattr(page, "get_ancestors"):
        return []
    # depth 1 — корень дерева, depth 2 — главная страница языковой версии
    return list(page.get_ancestors().filter(depth__gt=2).live().specific())


def _page_language_links(request, page):
    translations = {
        p.locale.language_code: p
        for p in page.get_translations(inclusive=True).live().public().select_related("locale")
    }
    links = []
    for code, _label in settings.LANGUAGES:
        target = translations.get(code)
        if target is not None:
            url = target.get_url(request)
            full_url = target.get_full_url(request)
        else:
            with translation.override(code):
                url = reverse("translation_missing", args=[page.pk])
            full_url = ""
        links.append((code, url, target is not None, full_url))
    return links


@register.simple_tag(takes_context=True)
def language_links(context):
    """Ссылки на все языковые версии текущей страницы.

    Если перевода нет, ссылка ведёт на страницу-уведомление, а не на текст
    с другого языка.
    """
    request = context.get("request")
    page = context.get("page")
    current = (translation.get_language() or "").lower()
    if isinstance(page, Page) and page.pk:
        raw = _page_language_links(request, page)
    else:
        path = request.get_full_path() if request else "/"
        raw = [(code, translate_url(path, code), True, "") for code, _label in settings.LANGUAGES]
    links = []
    for code, url, available, full_url in raw:
        meta = LANGUAGE_META[code]
        links.append(
            {
                "code": code,
                "label": meta["name_local"],
                "short": meta["short"],
                "hreflang": meta["hreflang"],
                "url": url,
                "full_url": full_url,
                "available": available,
                "active": code == current,
            }
        )
    return links


@register.simple_tag(takes_context=True)
def absolute_url(context, url):
    request = context.get("request")
    if not url:
        return ""
    if url.startswith("http"):
        return url
    if request is not None:
        return request.build_absolute_uri(url)
    return url


@register.simple_tag
def og_image_source(page):
    """Картинка для превью ссылки в соцсетях: обложка видео или записи, иначе обложка страницы."""
    return getattr(page, "poster", None) or getattr(page, "cover", None)


@register.simple_tag
def jsonld(data):
    """Структурированные данные Schema.org (JSON-LD), безопасно экранированные."""
    import json

    from django.utils.safestring import mark_safe

    payload = json.dumps(data, ensure_ascii=False)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    # Безопасно: JSON сериализован, символы < > & экранированы как \uXXXX,
    # поэтому выйти за пределы <script> невозможно.
    return mark_safe(f'<script type="application/ld+json">{payload}</script>')  # noqa: S308  # nosec B308 B703


@register.simple_tag(takes_context=True)
def org_jsonld(context):
    request = context.get("request")
    from core.models import SiteSettings

    site_settings = SiteSettings.load(request_or_site=request)
    data = {
        "@context": "https://schema.org",
        "@type": "GovernmentOrganization",
        "url": request.build_absolute_uri("/") if request else "",
    }
    if site_settings.org_name:
        data["name"] = site_settings.org_name
    if site_settings.email:
        data["email"] = site_settings.email
    if site_settings.phone:
        data["telephone"] = site_settings.phone
    if site_settings.address:
        data["address"] = site_settings.address
    same_as = [item["url"] for item in site_settings.social_links]
    if same_as:
        data["sameAs"] = same_as
    return jsonld(data)


@register.simple_tag(takes_context=True)
def news_jsonld(context, page):
    from core.models import SiteSettings

    request = context.get("request")
    data = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": page.title,
        "datePublished": page.date.isoformat() if page.date else None,
        "dateModified": page.last_published_at.isoformat() if page.last_published_at else None,
        "inLanguage": LANGUAGE_META.get(page.locale.language_code, {}).get("hreflang"),
        "mainEntityOfPage": page.get_full_url(request),
        "description": page.intro,
    }
    if page.cover:
        rendition = page.cover.get_rendition("fill-1200x630|format-jpeg")
        data["image"] = [request.build_absolute_uri(rendition.url) if request else rendition.url]
    site_settings = SiteSettings.load(request_or_site=request)
    if site_settings.org_name:
        data["publisher"] = {"@type": "GovernmentOrganization", "name": site_settings.org_name}
    return jsonld({k: v for k, v in data.items() if v})


@register.simple_tag
def icon(name, css_class=""):
    """Иконка из SVG-спрайта static/img/icons.svg (декоративная, скрыта от экранных дикторов)."""
    from django.templatetags.static import static
    from django.utils.html import format_html

    classes = f"icon {css_class}".strip()
    return format_html(
        '<svg class="{}" aria-hidden="true" focusable="false"><use href="{}#{}"></use></svg>',
        classes,
        static("img/icons.svg"),
        name,
    )


@register.simple_tag
def brand_art(css_class=""):
    """Линейный рисунок эмблемы из брендбука Фонда — фоновое украшение (скрыто от экранных дикторов).

    Цвет линий задаётся в CSS: основные — свойство stroke, головы фигур — color.
    """
    from django.templatetags.static import static
    from django.utils.html import format_html

    return format_html(
        '<svg class="{}" aria-hidden="true" focusable="false"><use href="{}#emblem-lines"></use></svg>',
        f"brand-art {css_class}".strip(),
        static("img/brand.svg"),
    )


@register.simple_tag
def emblem(css_class=""):
    """Векторная эмблема Фонда из брендбука (рядом всегда есть название, поэтому скрыта от экранных дикторов).

    Цвета задаются в CSS: руки и центральная фигура — свойство fill, боковые фигуры — color.
    На тёмном фоне по брендбуку используется белый вариант.
    """
    from django.templatetags.static import static
    from django.utils.html import format_html

    return format_html(
        '<svg class="{}" viewBox="0 0 100 91.12" aria-hidden="true" focusable="false">'
        '<use href="{}#emblem"></use></svg>',
        f"emblem {css_class}".strip(),
        static("img/brand.svg"),
    )


@register.simple_tag(takes_context=True)
def link_attrs(context, page):
    """Атрибуты ссылки на страницу: для «Ссылки на внешний сайт» — прямой адрес в новой вкладке."""
    from django.utils.html import format_html

    page = getattr(page, "specific", page)
    if getattr(page, "is_external_link", False):
        if page.open_in_new_tab:
            return format_html('href="{}" target="_blank" rel="noopener"', page.link_url)
        return format_html('href="{}"', page.link_url)
    return format_html('href="{}"', page.get_url(context.get("request")) or "#")


@register.filter
def localized_page(page):
    """Перевод страницы на активный язык (если опубликован), иначе сама страница."""
    return getattr(page, "localized", page) if page else page


NUMBER_RE = re.compile(r"[-+−]?\d[\d\s\u00a0\u202f]*([.,]\d+)?\s*%?")


# Сколько столбцов должно быть в таблице, чтобы на телефоне она показывалась карточками
STACK_MIN_COLUMNS = 4


@register.simple_tag
def grid_table(value, header_rows=0):
    """Строки таблицы с объединёнными ячейками (блок «Таблица с объединением ячеек»).

    Возвращает {"head": [...], "body": [...], "stack": bool}; каждая строка — список ячеек
    {"text", "rowspan", "colspan", "strong", "numeric"}, в таблице для карточек ещё "label" и "index".
    Ячейки, перекрытые объединением, пропускаются.
    """
    value = value or {}
    data = value.get("data") or []
    spans = {}
    covered = set()
    for merge in value.get("mergeCells") or []:
        try:
            row, col = int(merge["row"]), int(merge["col"])
            rowspan, colspan = max(1, int(merge.get("rowspan", 1))), max(1, int(merge.get("colspan", 1)))
        except (KeyError, TypeError, ValueError):
            continue
        spans[(row, col)] = (rowspan, colspan)
        for r in range(row, row + rowspan):
            for c in range(col, col + colspan):
                if (r, c) != (row, col):
                    covered.add((r, c))
    strong = {
        (int(cell.get("row", -1)), int(cell.get("col", -1)))
        for cell in value.get("cell") or []
        if "is-head" in str(cell.get("className", ""))
    }
    rows = []
    for r, row in enumerate(data):
        cells = []
        for c, text in enumerate(row or []):
            if (r, c) in covered:
                continue
            rowspan, colspan = spans.get((r, c), (1, 1))
            text = "" if text is None else str(text)
            cells.append(
                {
                    "text": text,
                    "rowspan": rowspan,
                    "colspan": colspan,
                    "strong": (r, c) in strong,
                    "numeric": c > 0 and bool(NUMBER_RE.fullmatch(text.strip())),
                }
            )
        rows.append(cells)
    header_rows = max(0, min(int(header_rows or 0), len(rows)))
    head, body = rows[:header_rows], rows[header_rows:]
    # Широкую простую таблицу (одна строка заголовков, без объединений) на телефоне
    # показываем карточками: каждой ячейке нужна подпись из заголовка её столбца.
    stack = (
        len(head) == 1
        and len(head[0]) >= STACK_MIN_COLUMNS
        and not spans
        and all(len(row) == len(head[0]) for row in body)
    )
    if stack:
        # Первый столбец из порядковых номеров («№») в карточке становится её номером
        index = all(row and row[0]["text"].strip().isdigit() for row in body)
        for row in body:
            for label, cell in zip(head[0], row, strict=True):
                cell["label"] = label["text"]
            row[0]["index"] = index
    return {"head": head, "body": body, "stack": stack}


@register.filter
def tel_href(phone):
    """Номер для ссылки tel:, без добавочного: «+998 71 238 69 00 (3359)» → «+998712386900»."""

    main = re.split(r"\(|доб|ext|qöş|қўш", str(phone or ""), maxsplit=1, flags=re.IGNORECASE)[0]
    digits = re.sub(r"\D", "", main)
    return f"+{digits}" if main.strip().startswith("+") else digits


@register.simple_tag
def glossary_groups(items):
    """Термины словаря по алфавиту, сгруппированные по первой букве (кавычки и знаки пропускаются)."""

    def key(item):
        term = str(item.get("term") or "")
        return re.sub(r"^[^\w]+", "", term).casefold()

    groups = []
    for item in sorted(items, key=key):
        letter = (key(item)[:1] or "#").upper()
        if groups and groups[-1]["letter"] == letter:
            groups[-1]["items"].append(item)
        else:
            groups.append({"letter": letter, "items": [item]})
    return groups
