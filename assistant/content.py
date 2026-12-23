"""Перевод содержимого сайта в простые блоки для окна помощника.

Окно получает не HTML, а список блоков (абзац, список, «название — значение», ссылка).
Браузер строит из них элементы сам, поэтому разметка из текстов на страницу не попадает.

Блоки:
    {"type": "p", "runs": [...]}                          абзац
    {"type": "h", "text": "..."}                          подзаголовок
    {"type": "ul" | "ol", "items": [[...], ...]}          список
    {"type": "facts", "items": [{"name", "value", "href"}, ...]}  главное: «Размер — до 50 БРВ»
    {"type": "link", "label", "url", "icon"}              ссылка отдельной строкой

Фрагмент строки (run): {"t": текст, "b": 1 — жирный, "href": адрес ссылки}.
"""

import re

from bs4 import BeautifulSoup, NavigableString, Tag
from wagtail.rich_text import expand_db_html

SAFE_HREF = re.compile(r"^(?:https?://|/(?!/)|tel:|mailto:|#)", re.IGNORECASE)
SPACES = re.compile(r"[ \t\r\n\xa0]+")
BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "div", "table", "tr", "td", "hr"}
# Больше этого объёма в окне не читают: дальше — ссылка на страницу сайта.
TEXT_LIMIT = 1400
TABLE_ROWS = 12
TABLE_COLUMNS = 5


def plain(html: str) -> str:
    """HTML → обычный текст одной строкой."""
    if "<" not in html and "&" not in html:
        return SPACES.sub(" ", html).strip()
    return SPACES.sub(" ", BeautifulSoup(html, "html.parser").get_text(" ")).strip()


def _runs(node, bold=False, href="") -> list[dict]:
    runs = []
    for child in node.children:
        if isinstance(child, NavigableString):
            text = SPACES.sub(" ", str(child))
            if text:
                run = {"t": text}
                if bold:
                    run["b"] = 1
                if href:
                    run["href"] = href
                runs.append(run)
        elif isinstance(child, Tag):
            if child.name == "br":
                runs.append({"t": "\n"})
            elif child.name in ("ul", "ol"):
                continue  # вложенные списки обрабатывает html_blocks
            else:
                link = child.get("href", "") if child.name == "a" else ""
                runs += _runs(
                    child,
                    bold or child.name in ("b", "strong"),
                    link if link and SAFE_HREF.match(link) else href,
                )
    return runs


def _trim(runs: list[dict]) -> list[dict]:
    if runs:
        runs[0]["t"] = runs[0]["t"].lstrip()
        runs[-1]["t"] = runs[-1]["t"].rstrip()
    return [run for run in runs if run["t"]]


def text_block(text: str) -> dict:
    return {"type": "p", "runs": [{"t": text}]}


def html_blocks(html: str) -> list[dict]:
    """HTML из редактора CMS → блоки."""
    if not html:
        return []
    soup = BeautifulSoup(expand_db_html(str(html)), "html.parser")
    blocks: list[dict] = []
    loose: list = []

    def flush():
        if loose:
            holder = soup.new_tag("p")
            for node in loose:
                holder.append(node)
            loose.clear()
            if runs := _trim(_runs(holder)):
                blocks.append({"type": "p", "runs": runs})

    def walk(node):
        for child in list(node.children):
            if not isinstance(child, Tag) or child.name not in BLOCK_TAGS:
                loose.append(child.extract())
                continue
            flush()
            if child.name in ("ul", "ol"):
                items = [_trim(_runs(item)) for item in child.find_all("li")]
                if items := [item for item in items if item]:
                    blocks.append({"type": child.name, "items": items})
            elif child.name[0] == "h" and child.name != "hr":
                if text := plain(str(child)):
                    blocks.append({"type": "h", "text": text})
            elif child.name in ("div", "blockquote"):
                walk(child)
                flush()
            elif child.name == "p" and (runs := _trim(_runs(child))):
                blocks.append({"type": "p", "runs": runs})

    walk(soup)
    flush()
    return blocks


def facts_block(text: str) -> list[dict]:
    """Строки «название: значение» → блок с главным."""
    items = []
    for line in text.splitlines():
        name, separator, value = line.partition(":")
        if separator and value.strip():
            items.append({"name": name.strip(), "value": value.strip()})
        elif line.strip():
            items.append({"name": "", "value": line.strip()})
    return [{"type": "facts", "items": items}] if items else []


def block_text(block: dict) -> str:
    """Текст блока — для подсчёта объёма и поиска."""
    if block["type"] == "p":
        return "".join(run["t"] for run in block["runs"])
    if block["type"] in ("ul", "ol"):
        return " ".join("".join(run["t"] for run in item) for item in block["items"])
    if block["type"] == "facts":
        return " ".join(f"{item['name']} {item['value']}" for item in block["items"])
    return block.get("text") or block.get("label") or ""


def limit_blocks(blocks: list[dict], limit: int = TEXT_LIMIT) -> tuple[list[dict], bool]:
    """Первые блоки общим объёмом до ``limit`` знаков. Второе значение — «есть продолжение»."""
    result, used = [], 0
    for block in blocks:
        size = len(block_text(block))
        if result and used + size > limit:
            while result and result[-1]["type"] == "h":
                result.pop()
            return result, True
        result.append(block)
        used += size
    return result, False


# ---------- Содержимое страниц (StreamField) ----------


def _link(label: str, url: str, icon: str = "external") -> dict:
    return {"type": "link", "label": label, "url": url, "icon": icon}


def _table_rows(value) -> list[list[str]]:
    """Строки простой таблицы. Большие таблицы и таблицы с объединёнными ячейками не разбираем."""
    if hasattr(value, "rows"):  # TypedTableBlock
        rows = [[plain(str(cell)) for cell in row] for row in value.rows]
        head = [column["heading"] for column in value.columns]
        rows = [head, *rows] if any(head) else rows
    else:
        value = value or {}
        if value.get("mergeCells"):
            return []
        rows = [[plain(str(cell or "")) for cell in row] for row in value.get("data") or []]
    rows = [row for row in rows if any(row)]
    if not rows or len(rows) > TABLE_ROWS or max(map(len, rows)) > TABLE_COLUMNS:
        return []
    return rows


def _table_blocks(caption: str, rows: list[list[str]], header_rows: int) -> list[dict]:
    if not rows:
        return []
    items = []
    for row in rows[header_rows:]:
        cells = row[1:] if len(row) > 2 and re.fullmatch(r"\d{1,3}\.?", row[0]) else row
        cells = [cell for cell in cells if cell]
        if cells:
            items.append([{"t": cells[0], "b": 1}, *([{"t": " — " + "; ".join(cells[1:])}] if cells[1:] else [])])
    blocks = [{"type": "h", "text": caption}] if caption else []
    return [*blocks, {"type": "ul", "items": items}] if items else []


# Блоки, пункты которых удобнее открывать кнопками: {тип: (поле со списком, поле с названием)}
ITEM_BLOCKS = {"accordion": ("items", "title"), "programs": ("cards", "title"), "definitions": ("items", "term")}


def split_items(body) -> list[dict]:
    """Пункты страницы, которые открываются отдельной кнопкой: вопросы, виды помощи, термины."""
    result = []
    for number, block in enumerate(body or []):
        if block.block_type not in ITEM_BLOCKS:
            continue
        items_field, title_field = ITEM_BLOCKS[block.block_type]
        for index, item in enumerate(block.value.get(items_field) or []):
            if title := plain(str(item.get(title_field) or "")):
                result.append(
                    {
                        "id": f"{number}-{index}",
                        "title": title,
                        "kind": block.block_type,
                        "value": item,
                        "glossary": is_glossary(block),
                    }
                )
    return result


def item_blocks(item: dict) -> list[dict]:
    """Содержимое одного пункта (см. ``split_items``)."""
    value = item["value"]
    if item["kind"] == "accordion":
        return html_blocks(value["body"].source if hasattr(value["body"], "source") else str(value["body"]))
    if item["kind"] == "definitions":
        return html_blocks(value["description"].source)
    blocks = html_blocks(value["amount"].source) if value.get("amount") else []
    facts = []
    for detail in value.get("details") or []:
        source = detail["text"].source
        if "<li" in source:
            blocks += [{"type": "h", "text": detail["label"]}, *html_blocks(source)]
        else:
            facts.append({"name": detail["label"], "value": plain(source)})
    return [*blocks, *([{"type": "facts", "items": facts}] if facts else [])]


def is_glossary(block) -> bool:
    return block.block_type == "definitions" and block.value.get("style") == "glossary"


def body_blocks(body, page_url=lambda page: page.url or "") -> list[dict]:
    """Содержимое страницы без пунктов, которые показываются кнопками."""
    blocks: list[dict] = []
    for block in body or []:
        kind, value = block.block_type, block.value
        if kind == "heading":
            blocks.append({"type": "h", "text": value["text"]})
        elif kind == "paragraph":
            blocks += html_blocks(value.source)
        elif kind == "notice":
            blocks += html_blocks(value["text"].source)
        elif kind == "quote":
            blocks.append(text_block(f"«{value['text']}»" + (f" — {value['author']}" if value.get("author") else "")))
        elif kind == "stats":
            facts = [{"name": item["label"], "value": item["value"]} for item in value["items"]]
            blocks.append({"type": "facts", "items": facts})
        elif kind == "definitions" and not is_glossary(block):
            facts = [{"name": item["term"], "value": plain(item["description"].source)} for item in value["items"]]
            blocks += [{"type": "h", "text": value["heading"]}] if value.get("heading") else []
            blocks.append({"type": "facts", "items": facts})
        elif kind == "table":
            rows = _table_rows(value["table"])
            header = 1 if any(column["heading"] for column in value["table"].columns) else 0
            blocks += _table_blocks(value.get("caption") or "", rows, header)
        elif kind == "data_table":
            rows = _table_rows(value["table"])
            blocks += _table_blocks(plain(value.get("caption") or ""), rows, value.get("header_rows") or 0)
        elif kind == "legal_acts":
            for item in value["items"]:
                label = f"{item['title']}. {item['name']}" if item.get("name") else item["title"]
                blocks.append(_link(label, item["url"], "document") if item.get("url") else text_block(label))
        elif kind == "documents":
            for item in value["documents"]:
                if item["document"]:
                    blocks.append(_link(item["title"] or item["document"].title, item["document"].url, "download"))
        elif kind == "link_cards":
            for item in value["cards"]:
                url = page_url(item["page"]) if item.get("page") else item.get("url")
                if url:
                    blocks.append(_link(item["title"], url, "arrow-right" if item.get("page") else "external"))
        elif kind == "cta":
            url = page_url(value["page"]) if value.get("page") else value.get("url")
            blocks.append(text_block(value["text"] or value["title"]))
            if url:
                blocks.append(_link(value["button_text"], url, "arrow-right" if value.get("page") else "external"))
        elif kind == "partners":
            for item in value["partners"]:
                blocks.append(
                    _link(item["name"], item["url"], "globe") if item.get("url") else text_block(item["name"])
                )
        elif kind == "org_chart":
            names = [value["head"], value.get("deputy"), *(unit["name"] for unit in value["units"])]
            blocks.append({"type": "ul", "items": [[{"t": name}] for name in names if name]})
    return blocks
