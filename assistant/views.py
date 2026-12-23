"""Адреса, к которым обращается окно помощника. Ответы — JSON, см. nodes.py.

Адреса не используют cookie и ничего не меняют на сайте, кроме обезличенных счётчиков,
поэтому токен CSRF им не нужен; запросы с чужих сайтов отклоняются по заголовкам браузера.
Текст вопроса нигде не сохраняется и не попадает в журналы.
"""

import json
import logging
import unicodedata
from functools import wraps
from urllib.parse import urlsplit

from django.http import HttpRequest, JsonResponse
from django.utils import translation
from django.utils.translation import gettext
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET, require_POST

from core.languages import LANGUAGE_META
from core.security import client_ip

from . import nodes, search
from .content import text_block
from .counters import bump
from .limits import RateLimit
from .models import AssistantCounter, AssistantSettings

logger = logging.getLogger(__name__)

MAX_BODY = 4096
MAX_QUESTION = 300
NODE_SECONDS = 300

questions_limit = RateLimit(limit=20)
events_limit = RateLimit(limit=60)


def html_lang(lang: str) -> str:
    return LANGUAGE_META[lang]["hreflang"]


def _json(data: dict, status: int = 200) -> JsonResponse:
    response = JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex"
    return response


def _assistant_view(view):
    """Язык из адреса; выключенный помощник не отвечает; сбой не показывает подробностей."""

    @wraps(view)
    def wrapper(request: HttpRequest, lang: str, **kwargs):
        if lang not in LANGUAGE_META:
            return _json({"error": "not_found"}, status=404)
        with translation.override(lang):
            if not AssistantSettings.load().enabled:
                return _json({"error": "disabled"}, status=404)
            return view(request, lang, **kwargs)

    return wrapper


def _foreign(request: HttpRequest) -> bool:
    """Запрос отправлен с чужого сайта."""
    if request.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
        return True
    origin = request.headers.get("Origin")
    return bool(origin) and urlsplit(origin).netloc != request.get_host()


def _payload(request: HttpRequest) -> dict | None:
    """Тело запроса — небольшой JSON-объект. Иначе None."""
    if request.content_type != "application/json" or _foreign(request):
        return None
    try:
        size = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        return None
    if not 0 < size <= MAX_BODY:
        return None
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


@require_GET
@_assistant_view
def node(request: HttpRequest, lang: str, name: str):
    """Экран помощника: меню, ответ, раздел или страница сайта, цитата из закона."""
    try:
        if name == "home":
            page = request.GET.get("page", "")
            data = nodes.home_node(int(page) if page.isdecimal() and len(page) < 10 else None)
        else:
            data = nodes.build(name)
    except nodes.NodeNotFoundError:
        return _json({"error": "not_found"}, status=404)
    if name.startswith("a/"):
        bump(lang, AssistantCounter.VIEW, topic=name[2:])
    response = _json({"lang": html_lang(lang), **data})
    response["Cache-Control"] = f"public, max-age={NODE_SECONDS}"
    return response


def _message(text: str, buttons: list[dict]) -> dict:
    return {"node": "", "title": "", "blocks": [text_block(text)], "buttons": buttons}


def _titled_buttons(names: list[str]) -> list[dict]:
    """Кнопки готовых ответов по их адресам («a/repay»), в том же порядке."""
    found = {answer.key: answer for answer in nodes.live_answers().filter(key__in=[name[2:] for name in names])}
    return nodes.answer_buttons(found[name[2:]] for name in names if name[2:] in found)


def _reply(found: search.Found) -> dict:
    options = AssistantSettings.load()
    if found.outcome in ("answer", "page", "law"):
        data = nodes.build(found.nodes[0])
        shown = {item.get("node") for item in data["buttons"]}
        if similar := _titled_buttons([name for name in found.similar if name not in shown]):
            data["hints"] = {"title": gettext("Perhaps you were asking about"), "buttons": similar}
        return data
    operator = nodes.operator_button(options)
    if found.outcome == "suggest":
        return _message(gettext("Choose the topic closest to your question:"), _titled_buttons(found.nodes)) | {
            "more": operator
        }
    text = gettext(
        "I could not find confirmed information on your question in the Fund’s official documents. "
        "To avoid giving you wrong information, I suggest asking an operator of the Fund."
    )
    menu = nodes.button(gettext("Choose a topic"), node="home", icon="grip")
    return _message(text, [*operator, menu])


@csrf_exempt
@require_POST
@sensitive_variables("data", "text")
@_assistant_view
def ask(request: HttpRequest, lang: str):
    """Ответ на вопрос, написанный своими словами."""
    data = _payload(request)
    text = data.get("question") if data else None
    if not isinstance(text, str):
        return _json({"error": "bad_request"}, status=400)
    text = " ".join("".join(c if unicodedata.category(c)[0] != "C" else " " for c in text).split())
    if not text or len(text) > MAX_QUESTION:
        return _json({"error": "bad_request"}, status=400)
    if not questions_limit.allow(client_ip(request)):
        return _json({"error": "too_many"}, status=429)
    if search.has_personal_data(text):
        bump(lang, AssistantCounter.ASK, AssistantCounter.PERSONAL)
        warning = gettext(
            "It looks like your message contains personal data. Please do not send passport details, "
            "PINFL, card or phone numbers here. Ask the question without them."
        )
        return _json({"lang": html_lang(lang), "outcome": "personal", **_message(warning, [])})

    found = search.ask(text, lang)
    with translation.override(found.lang):
        try:
            reply = _reply(found)
        except nodes.NodeNotFoundError:  # ответ скрыли между поиском и показом
            found = search.Found("none", lang)
            reply = _reply(found)
    topic = found.nodes[0][2:] if found.outcome == "answer" else ""
    bump(found.lang, AssistantCounter.ASK, found.outcome, topic)
    return _json({"lang": html_lang(found.lang), "outcome": found.outcome, **reply})


EVENTS = {
    "open": AssistantCounter.OPEN,
    "operator": AssistantCounter.OPERATOR,
    "yes": AssistantCounter.HELPFUL,
    "no": AssistantCounter.UNHELPFUL,
}


@csrf_exempt
@require_POST
@_assistant_view
def event(request: HttpRequest, lang: str):
    """Обезличенная отметка: окно открыли, перешли к оператору, ответ помог или нет."""
    data = _payload(request)
    name = data.get("event") if data else None
    if not isinstance(name, str) or name not in EVENTS:
        return _json({"error": "bad_request"}, status=400)
    if not events_limit.allow(client_ip(request)):
        return _json({"error": "too_many"}, status=429)
    topic = data.get("topic")
    known = name in ("yes", "no") and topic in list(nodes.live_answers().values_list("key", flat=True))
    if name in ("yes", "no") and not known:
        return _json({"error": "bad_request"}, status=400)
    bump(lang, EVENTS[name], topic=topic if known else "")
    return _json({"ok": True})
