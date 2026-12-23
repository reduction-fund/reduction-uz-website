"""Начальная база помощника: ответы, правовая основа и величины из каталога ``assistant/seed``.

Файлы:

* ``<язык>.txt`` — тексты ответов. Каждый ответ начинается строкой ``[код]``, дальше разделы:

      label: Название
      attach: contacts          (не обязательно, см. Answer.ATTACH_CHOICES)
      facts:                    «название: значение», по одному на строку
      text:                     абзацы; строки «- …» и «1. …» — списки; **жирный**; [текст](ссылка)
      questions:                как об этом спрашивают, по одному на строку

* ``structure.json`` — общее для всех языков: порядок, пункты акта, страницы сайта, кнопки;
* ``act158.txt`` — текст Положения с lex.uz.

Загрузка (``load``) не трогает то, что изменили сотрудники: новая версия файла обновляет
только ответы, которых не касались в админке, а удалённые ответы не возвращаются.
"""

import hashlib
import json
import re
from datetime import date
from pathlib import Path

from django.db import transaction
from django.utils.html import escape

from core.govuz import find_homes, find_page
from core.languages import LANGUAGE_META, field_suffix
from core.models import ContentImport

from .models import Answer, AnswerLink, AssistantSettings, LegalSource

SEED_DIR = Path(__file__).resolve().parent / "seed"
IMPORT_NAME = "assistant-answers"
LANGS = tuple(LANGUAGE_META)
TEXT_FIELDS = ("label", "facts", "text", "questions")

INLINE_RE = re.compile(r"\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^)\s]+)\)")
NUMBERED_RE = re.compile(r"^\d+\. ")


def parse_answers(text: str) -> dict[str, dict]:
    """Разбирает файл с текстами ответов: {код: {"label", "attach", "facts", "text", "questions"}}."""
    answers: dict[str, dict] = {}
    current: dict | None = None
    section = None
    for line in text.splitlines():
        line = line.rstrip()
        if line.startswith("#") or not line:
            continue
        if match := re.fullmatch(r"\[([a-z0-9-]+)\]", line):
            current = {"label": "", "attach": "", "facts": [], "text": [], "questions": []}
            answers[match.group(1)] = current
            section = None
        elif current is None:
            raise ValueError(f"Строка вне ответа: {line}")
        elif line in ("facts:", "text:", "questions:"):
            section = line[:-1]
        elif section is None:
            name, _, value = line.partition(": ")
            if name not in ("label", "attach"):
                raise ValueError(f"Неизвестное поле: {line}")
            current[name] = value
        else:
            current[section].append(line)
    return answers


def _inline(text: str) -> str:
    result, position = [], 0
    for match in INLINE_RE.finditer(text):
        result.append(escape(text[position : match.start()]))
        if match.group(1):
            result.append(f"<b>{escape(match.group(1))}</b>")
        else:
            result.append(f'<a href="{escape(match.group(3))}">{escape(match.group(2))}</a>')
        position = match.end()
    result.append(escape(text[position:]))
    return "".join(result)


def to_html(lines: list[str]) -> str:
    """Простая разметка файла → HTML поля «Ответ»."""
    html, open_list = [], None
    for line in lines:
        kind = "ul" if line.startswith("- ") else "ol" if NUMBERED_RE.match(line) else None
        if kind != open_list:
            if open_list:
                html.append(f"</{open_list}>")
            if kind:
                html.append(f"<{kind}>")
            open_list = kind
        if kind == "ul":
            html.append(f"<li>{_inline(line[2:])}</li>")
        elif kind == "ol":
            html.append(f"<li>{_inline(NUMBERED_RE.sub('', line, count=1))}</li>")
        else:
            html.append(f"<p>{_inline(line)}</p>")
    if open_list:
        html.append(f"</{open_list}>")
    return "".join(html)


def parse_act(text: str) -> tuple[str, dict[str, str]]:
    """Текст акта и ссылки на его пункты: «95. … {8045896}» → {"95": "-8045896"}."""
    lines, anchors = [], {}
    for line in text.splitlines():
        if not line or line.startswith("# "):
            continue
        if match := re.search(r" \{(\d+)\}$", line):
            line = line[: match.start()]
            anchors.setdefault(line.split(".", 1)[0], f"-{match.group(1)}")
        lines.append(line)
    return "\n".join(lines), anchors


def read_seed() -> dict:
    """Содержимое каталога seed в виде готовых значений полей."""
    structure = json.loads((SEED_DIR / "structure.json").read_text(encoding="utf-8"))
    texts = {lang: parse_answers((SEED_DIR / f"{lang}.txt").read_text(encoding="utf-8")) for lang in LANGS}
    answers = []
    for order, item in enumerate(structure["answers"], start=1):
        values = {}
        for lang in LANGS:
            source = texts[lang][item["key"]]
            suffix = field_suffix(lang)
            values[f"label_{suffix}"] = source["label"]
            values[f"facts_{suffix}"] = "\n".join(source["facts"])
            values[f"text_{suffix}"] = to_html(source["text"])
            values[f"questions_{suffix}"] = "\n".join(source["questions"])
        answers.append(
            {
                "key": item["key"],
                "values": {
                    **values,
                    "icon": item["icon"],
                    "on_home": item.get("home", False),
                    "sort_order": order * 10,
                    "points": item.get("points", ""),
                    "attach": texts["ru"][item["key"]]["attach"],
                },
                "has_act": bool(item.get("points") or item.get("act")),
                "page": item.get("page", ""),
                "next": item.get("next", []),
            }
        )
    act = dict(structure["act"])
    act["text"], act["anchors"] = parse_act((SEED_DIR / act["file"]).read_text(encoding="utf-8"))
    return {"answers": answers, "act": act, "amounts": structure["amounts"]}


def seed_version() -> str:
    """Отпечаток файлов seed: меняется вместе с их содержимым."""
    digest = hashlib.sha256()
    for path in sorted(SEED_DIR.iterdir()):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _fingerprint(answer: Answer) -> str:
    """Отпечаток содержимого ответа: по нему видно, правили ли ответ после загрузки."""
    parts = [str(getattr(answer, f"{name}_{field_suffix(lang)}")) for lang in LANGS for name in TEXT_FIELDS]
    parts += [answer.points, answer.attach, str(answer.live)]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]


def _act_fingerprint(act: LegalSource) -> str:
    parts = [act.url, str(act.edition_date), str(act.checked_at), act.text, json.dumps(act.anchors, sort_keys=True)]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]


def _find_page(path: str):
    """Страница раздела по адресу вида «services/loan» (на языке по умолчанию)."""
    home = next(iter(find_homes().values()), None)
    return find_page(home, path) if path and home else None


@transaction.atomic
def load() -> dict[str, int]:
    """Загружает базу. Возвращает число созданных, обновлённых и сохранённых без изменений ответов."""
    seed = read_seed()
    mark = ContentImport.objects.filter(name=IMPORT_NAME).first()
    loaded = json.loads(mark.report) if mark and mark.report.startswith("{") else {}
    before: dict[str, str] = loaded.get("answers", {})
    report = {"created": 0, "updated": 0, "kept": 0}

    act_data = seed["act"]
    act_values = {
        **{f"title_{field_suffix(lang)}": act_data["title"][lang] for lang in LANGS},
        "url": act_data["url"],
        "edition_date": date.fromisoformat(act_data["edition"]),
        "checked_at": date.fromisoformat(act_data["checked"]),
        "text": act_data["text"],
        "anchors": act_data["anchors"],
    }
    act = LegalSource.objects.filter(key=act_data["key"]).first()
    # Акт, который правили в админке, не трогаем
    act_loaded = act is None or loaded.get("act") == _act_fingerprint(act)
    if act_loaded:
        act = act or LegalSource(key=act_data["key"])
        for name, value in act_values.items():
            setattr(act, name, value)
        act.save()

    answers, changed = {}, []
    for item in seed["answers"]:
        answer = Answer.objects.filter(key=item["key"]).first()
        if answer is None and item["key"] in before:
            continue  # удалён сотрудником
        if answer is not None and before.get(item["key"]) != _fingerprint(answer):
            answers[item["key"]] = answer
            report["kept"] += 1
            continue
        report["created" if answer is None else "updated"] += 1
        answer = answer or Answer(key=item["key"])
        for name, value in item["values"].items():
            setattr(answer, name, value)
        answer.source = act if item["has_act"] else None
        answer.page = _find_page(item["page"]) or answer.page
        answer.save()
        answers[item["key"]] = answer
        changed.append(item)
    for item in changed:
        answer = answers[item["key"]]
        AnswerLink.objects.filter(answer=answer).delete()
        targets = [answers[key] for key in item["next"] if key in answers]
        AnswerLink.objects.bulk_create(
            AnswerLink(answer=answer, target=target, sort_order=number) for number, target in enumerate(targets)
        )

    options = AssistantSettings.load()
    amounts = seed["amounts"]
    since = date.fromisoformat(amounts["since"])
    if options.base_amount is None or (options.amounts_since and options.amounts_since < since):
        options.base_amount = amounts["base_amount"]
        options.min_wage = amounts["min_wage"]
        options.amounts_since = since
        options.amounts_url = amounts["url"]
    options.save()

    # Отпечатки берём из базы: поля могли нормализоваться при сохранении.
    marks = dict(before)
    marks.update({item["key"]: _fingerprint(Answer.objects.get(key=item["key"])) for item in changed})
    act.refresh_from_db()
    act_mark = _act_fingerprint(act) if act_loaded else loaded.get("act", "")
    # Структуры сайта ещё нет (новая установка): страницы свяжем при следующей загрузке
    pages_found = all(answers[item["key"]].page_id for item in changed if item["page"])
    report_data = {"version": seed_version(), "act": act_mark, "answers": marks, "pages": pages_found}
    ContentImport.objects.update_or_create(name=IMPORT_NAME, defaults={"report": json.dumps(report_data)})
    return report


def is_loaded() -> bool:
    """Текущая версия файлов уже загружена, страницы сайта найдены."""
    mark = ContentImport.objects.filter(name=IMPORT_NAME).first()
    if mark is None or not mark.report.startswith("{"):
        return False
    report = json.loads(mark.report)
    return report.get("version") == seed_version() and report.get("pages", False)
