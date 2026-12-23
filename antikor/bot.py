"""Логика антикоррупционного бота.

Заявитель (личный чат с ботом): язык → Ф. И. О. → телефон → регион → текст → проверка
сводки → отправка. После отправки всё, что заявитель пишет (текст, фото, документы,
голосовые, видео, альбомы), копируется в тему обращения в группе ответственных.

Группа ответственных — закрытая супергруппа с темами (Forum Topics). На каждое обращение
бот создаёт тему «🆕 Обращение №N | Фамилия И.О.» и закрепляет в ней карточку с кнопками
«Взять в работу» и «Закрыть обращение». Всё, что ответственный пишет в теме, бот отправляет
заявителю; сообщения, начинающиеся с «!» или #comment, — служебные заметки, заявителю
не уходят. Отвечать заявителям могут только люди из списка ответственных.

Надёжность: каждое сообщение сначала сохраняется в базе (AppealMessage со статусом
«ожидает отправки»), затем отправляется. Если Telegram недоступен, process_pending
повторяет попытки. Повторно доставленные Telegram обновления отбрасываются (ProcessedUpdate).
В журнал не пишутся персональные данные — только номера обращений и коды ошибок.
"""

import html
import logging
import re
import secrets
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from . import districts, texts
from .models import Appeal, AppealMessage, Chat, MessageLink, ProcessedUpdate, TelegramBotSettings
from .telegram import TelegramError, TelegramNetworkError

logger = logging.getLogger("antikor")

NAME_MIN, NAME_MAX = 3, 150
TEXT_MIN, TEXT_LIMIT = 10, 3000
# Длинный текст пересылается копией, чтобы не превысить лимит Telegram (4096 символов).
INLINE_TEXT_MAX = 3500
CAPTION_MAX = 1024
INTERNAL_PREFIXES = ("!", "#comment")
ANONYMOUS_ADMIN_ID = 1087968824  # @GroupAnonymousBot: так Telegram показывает анонимного администратора

# Повторные попытки доставки при сбоях связи с Telegram.
MAX_ATTEMPTS = 10
MAX_RETRY_AGE = timedelta(hours=24)
PENDING_BATCH = 20
# Части альбома приходят отдельными сообщениями, а подпись — только у одной из них (в разных
# приложениях это первая или последняя). Ответ альбомом ждёт столько после последней части.
ALBUM_WAIT = timedelta(seconds=3)
TOPICS_PER_CYCLE = 5
CARDS_PER_UPDATE = 5  # сколько карточек одного заявителя обновлять за раз при смене @имени
PROCESSED_UPDATES_TTL = timedelta(days=7)
# Выбор обращения (если открыто несколько) действует для следующих сообщений ещё 30 минут.
CHOICE_TTL = timedelta(minutes=30)
TOPIC_COLORS = {"new": 0x6FB9F0, "in_progress": 0xFFD67E, "closed": 0x8EEE98}

CAPTION_KINDS = ("photo", "video", "document", "audio", "voice", "animation")


class State:
    IDLE = ""
    LANGUAGE = "language"
    NAME = "name"
    PHONE = "phone"
    REGION = "region"
    DISTRICT = "district"
    TEXT = "text"
    CONFIRM = "confirm"
    SENT = "sent"


FORM_STATES = (State.LANGUAGE, State.NAME, State.PHONE, State.REGION, State.DISTRICT, State.TEXT, State.CONFIRM)

MESSAGE_KINDS = (
    "text",
    "photo",
    "video",
    "document",
    "voice",
    "audio",
    "video_note",
    "animation",
    "sticker",
    "location",
    "venue",
    "contact",
    "poll",
    "dice",
)


def message_kind(message: dict) -> str:
    return next((kind for kind in MESSAGE_KINDS if kind in message), "other")


def has_content(message: dict) -> bool:
    """Служебные сообщения (тема создана, участник добавлен, закреплено…) содержимого не имеют."""
    return any(kind in message for kind in MESSAGE_KINDS)


def message_file_id(message: dict, kind: str) -> str:
    value = message.get(kind)
    if kind == "photo" and isinstance(value, list) and value:
        return (value[-1].get("file_id") or "")[:255]
    if isinstance(value, dict):
        return (value.get("file_id") or "")[:255]
    return ""


def message_text(message: dict) -> str:
    return message.get("text") or message.get("caption") or ""


def is_internal(text: str) -> bool:
    lowered = (text or "").lstrip().lower()
    return any(lowered.startswith(prefix) for prefix in INTERNAL_PREFIXES)


def normalize_phone(raw: str) -> str | None:
    """Приводит номер к виду +998 90 123 45 67 (или +<код страны><номер> для иностранных)."""
    raw = (raw or "").strip()
    if not re.fullmatch(r"\+?[\d\s\-()]{7,25}", raw):
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10 and digits.startswith("8"):  # старый формат 8 (90) 123-45-67
        digits = digits[1:]
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) == 12 and digits.startswith("998"):
        return f"+998 {digits[3:5]} {digits[5:8]} {digits[8:10]} {digits[10:12]}"
    if raw.startswith("+") and 10 <= len(digits) <= 15:
        return "+" + digits
    return None


def esc(value) -> str:
    return html.escape(str(value or ""), quote=False)


def inline_keyboard(rows: list[list[tuple[str, str]]]) -> dict:
    return {"inline_keyboard": [[{"text": text, "callback_data": data} for text, data in row] for row in rows]}


def person_name(user: dict | None) -> str:
    user = user or {}
    name = " ".join(filter(None, [user.get("first_name"), user.get("last_name")])).strip()
    if user.get("username"):
        name = f"{name} (@{user['username']})" if name else f"@{user['username']}"
    return name[:200] or str(user.get("id", ""))


def short_error(exc: Exception) -> str:
    """Описание ошибки Telegram без лишнего (в нём нет персональных данных и токена)."""
    if isinstance(exc, TelegramError):
        return f"{exc.error_code}: {exc.description}"[:300]
    return str(exc)[:300] or exc.__class__.__name__


def is_retryable(exc: Exception) -> bool:
    if isinstance(exc, TelegramNetworkError):
        return True
    code = getattr(exc, "error_code", None) or 0
    return code == 429 or code >= 500


def topic_problem(exc: Exception) -> str | None:
    """'closed' — тему закрыли вручную; 'missing' — тему удалили; None — другая ошибка."""
    if not isinstance(exc, TelegramError):
        return None
    description = (exc.description or "").lower()
    if "topic_closed" in description:
        return "closed"
    if any(mark in description for mark in ("thread not found", "topic_deleted", "topic_id_invalid")):
        return "missing"
    return None


def topic_link(group_id: int, thread_id: int) -> str:
    internal = str(group_id).removeprefix("-100").lstrip("-")
    return f"https://t.me/c/{internal}/{thread_id}"


REMOVE_KEYBOARD = {"remove_keyboard": True}

# Кнопки шага проверяются по коду в callback_data, а не по номеру сообщения: если Telegram
# доставил сообщение, но ответ сервера потерялся (медленная связь), номер неизвестен,
# а кнопки всё равно должны работать. Код меняется на каждом шаге — старые кнопки не действуют.
STEP_MESSAGE_KEYS = {
    "lang": "lang_msg",
    "region": "region_msg",
    "district": "district_msg",
    "confirm": "summary_msg",
}
BACK = "back"  # district:back — вернуться к выбору региона


def new_step_key() -> str:
    return secrets.token_hex(3)


class AppealBot:
    def __init__(self, api, group_id: int | None = None, reviewer_ids=(), background=None):
        self.api = api
        self.group_id = group_id
        self.reviewer_ids = frozenset(reviewer_ids or ())
        # Вызовы, результата которых пользователь не ждёт (ответ на нажатие, снять кнопки,
        # отметить выбранный вариант), выполняются в фоне: следующий шаг приходит без задержки.
        self.background = background
        self.update_id = None

    # ------------------------------------------------------------------ вход

    def handle_update(self, update: dict) -> None:
        update_id = update.get("update_id")
        if update_id is not None:
            _record, created = ProcessedUpdate.objects.get_or_create(update_id=update_id)
            if not created:
                logger.info("Обновление %s уже обработано, пропускаю", update_id)
                return
        self.update_id = update_id
        if "message" in update:
            self.on_message(update["message"])
        elif "callback_query" in update:
            self.on_callback(update["callback_query"])

    # ------------------------------------------------------------ отправка

    def send(
        self,
        chat_id: int,
        text: str,
        markup: dict | None = None,
        reply_to: int | None = None,
        thread_id: int | None = None,
    ) -> int | None:
        """Отправляет сообщение; ошибки (бот заблокирован, нет связи) только пишет в журнал."""
        try:
            return self.api.send_message(chat_id, text, markup, reply_to, thread_id=thread_id)["message_id"]
        except (TelegramError, TelegramNetworkError) as exc:
            logger.warning("Сообщение не отправлено: %s", short_error(exc))
            return None

    def quietly(self, method, *args) -> None:
        try:
            method(*args)
        except (TelegramError, TelegramNetworkError) as exc:
            logger.info("Telegram: %s", short_error(exc))

    def later(self, method, *args) -> None:
        """Необязательный вызов Telegram: в фоне, если есть пул потоков, иначе сразу."""
        if self.background is None:
            self.quietly(method, *args)
        else:
            self.background(self.quietly, method, *args)

    # ------------------------------------------------------------ сообщения

    def get_chat(self, user: dict | None, chat_id: int) -> Chat:
        user = user or {}
        chat, _created = Chat.objects.get_or_create(chat_id=chat_id)
        username = (user.get("username") or "")[:64]
        name = " ".join(filter(None, [user.get("first_name"), user.get("last_name")]))[:200]
        if (chat.username, chat.telegram_name) != (username, name):
            chat.username, chat.telegram_name = username, name
            chat.save(update_fields=["username", "telegram_name", "updated_at"])
        self.update_usernames(chat)
        return chat

    def update_usernames(self, chat: Chat) -> None:
        """Заявитель задал, сменил или убрал @имя после отправки обращения — обновляет его в обращениях."""
        stale = chat.appeals.exclude(telegram_username=chat.username)
        cards = list(stale.filter(status__in=Appeal.OPEN_STATUSES).order_by("-created_at")[:CARDS_PER_UPDATE])
        stale.update(telegram_username=chat.username)
        for appeal in cards:
            appeal.telegram_username = chat.username
            self.update_card(appeal)

    def on_message(self, message: dict) -> None:
        chat_info = message.get("chat") or {}
        chat_id = chat_info.get("id")
        if chat_id is None:
            return
        text = (message.get("text") or "").strip()
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""

        if chat_info.get("type") == "private":
            if command == "/id":
                language = Chat.objects.filter(chat_id=chat_id).values_list("language", flat=True).first()
                self.send(chat_id, texts.t(language, "your_id", id=chat_id))
                return
            self.on_private_message(message, text, command)
        elif self.group_id is not None and chat_id == self.group_id:
            self.on_group_message(message, command)
        elif command == "/id":
            # В других группах бот отвечает только на /id — чтобы узнать ID группы при настройке.
            self.reply_group_id(message)

    def on_private_message(self, message: dict, text: str, command: str) -> None:
        chat = self.get_chat(message.get("from"), message["chat"]["id"])

        if command == "/start":
            self.ask_language(chat)
            return
        if text in texts.all_texts("new_appeal"):
            self.begin(chat)
            return

        # Ответ (Reply) заявителя на сообщение по обращению — дополнение к этому обращению,
        # на каком бы шаге заявитель ни находился (если обращение ещё открыто).
        appeal, reply_item = self.replied_appeal(chat, message.get("reply_to_message"))
        if appeal is not None and appeal.is_open:
            self.accept_followup(chat, appeal, message, reply_item)
            return

        handlers = {
            State.LANGUAGE: self.on_language_message,
            State.NAME: self.on_name,
            State.PHONE: self.on_phone,
            State.REGION: self.on_region_message,
            State.DISTRICT: self.on_region_message,
            State.TEXT: self.on_text,
            State.CONFIRM: self.on_text,
        }
        handler = handlers.get(chat.state)
        if handler is not None:
            handler(chat, message)  # заявитель заполняет форму: сообщения не перехватываются
        else:
            self.on_followup(chat, message)

    # ------------------------------------------------------------ шаги

    def ask_language(self, chat: Chat) -> None:
        key = new_step_key()
        markup = inline_keyboard([[(label, f"lang:{code}:{key}")] for code, label in texts.LANGUAGES])
        chat.state = State.LANGUAGE
        chat.draft = {"key": key}
        chat.save(update_fields=["state", "draft", "updated_at"])
        chat.draft["lang_msg"] = self.send(chat.chat_id, texts.CHOOSE_LANGUAGE, markup)
        chat.save(update_fields=["draft", "updated_at"])

    def on_language_message(self, chat: Chat, message: dict) -> None:
        self.ask_language(chat)

    def begin(self, chat: Chat, intro: str | None = None) -> None:
        """Начинает заполнение обращения с шага «Ф. И. О.» на выбранном языке."""
        if not chat.language:
            self.ask_language(chat)
            return
        lang = chat.language
        intro = intro if intro is not None else texts.t(lang, "welcome")
        text = f"{intro}\n\n{texts.t(lang, 'privacy')}\n\n{texts.t(lang, 'ask_name')}"
        self.send(chat.chat_id, text, REMOVE_KEYBOARD)
        chat.state = State.NAME
        chat.draft = {}
        chat.save(update_fields=["state", "draft", "updated_at"])

    def on_name(self, chat: Chat, message: dict) -> None:
        name = " ".join((message.get("text") or "").split())
        valid = (
            NAME_MIN <= len(name) <= NAME_MAX and not name.startswith("/") and re.search(r"[^\W\d_]", name) is not None
        )
        if not valid:
            self.send(chat.chat_id, texts.t(chat.language, "bad_name"))
            return
        chat.draft["name"] = name
        chat.state = State.PHONE
        chat.save(update_fields=["state", "draft", "updated_at"])
        self.ask_phone(chat, "ask_phone")

    def ask_phone(self, chat: Chat, key: str) -> None:
        markup = {
            "keyboard": [[{"text": texts.t(chat.language, "share_phone"), "request_contact": True}]],
            "resize_keyboard": True,
            "one_time_keyboard": True,
            "input_field_placeholder": "+998 90 123 45 67",
        }
        self.send(chat.chat_id, texts.t(chat.language, key), markup)

    def on_phone(self, chat: Chat, message: dict) -> None:
        contact = message.get("contact")
        if contact:
            digits = re.sub(r"\D", "", contact.get("phone_number") or "")
            phone = normalize_phone("+" + digits) or ("+" + digits if digits else None)
        else:
            phone = normalize_phone(message.get("text") or "")
        if not phone:
            self.ask_phone(chat, "bad_phone")
            return
        chat.draft["phone"] = phone
        chat.state = State.REGION
        self.send(chat.chat_id, texts.t(chat.language, "phone_saved", phone=esc(phone)), REMOVE_KEYBOARD)
        self.ask_region(chat)

    def ask_region(self, chat: Chat) -> None:
        lang = chat.language
        key = chat.draft["key"] = new_step_key()
        buttons = [(texts.region_button(code, lang), f"region:{code}:{key}") for code in texts.REGION_CODES]
        rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        chat.draft["region_msg"] = None
        chat.save(update_fields=["state", "draft", "updated_at"])
        chat.draft["region_msg"] = self.send(chat.chat_id, texts.t(lang, "ask_region"), inline_keyboard(rows))
        chat.save(update_fields=["draft", "updated_at"])

    def district_menu(self, chat: Chat) -> tuple[str, dict]:
        """Вопрос и кнопки шага «Район»: список региона или районы в составе выбранного города."""
        lang = chat.language
        region = chat.draft["region"]
        city = chat.draft.get("city", "")
        key = chat.draft["key"] = new_step_key()
        if city:
            rows = [
                [(label, f"district:{code}:{key}") for label, code in row]
                for row in districts.city_district_rows(region, city, lang)
            ]
            rows.append([(texts.t(lang, "other_city_part"), f"district:{city}:{key}")])
            rows.append([(texts.t(lang, "back"), f"district:{BACK}:{key}")])
            city_name = districts.district_name(region, city, lang)
            text = texts.t(lang, "ask_city_district", city=esc(city_name[:1].upper() + city_name[1:]))
        else:
            rows = [
                [(label, f"district:{code}:{key}") for label, code in row]
                for row in districts.district_rows(region, lang)
            ]
            rows.append([(texts.t(lang, "back_to_regions"), f"district:{BACK}:{key}")])
            text = texts.t(lang, "ask_district", region=esc(texts.region_name(region, lang)))
        return text, inline_keyboard(rows)

    def ask_district(self, chat: Chat) -> None:
        chat.draft["city"] = ""
        text, markup = self.district_menu(chat)
        chat.draft["district_msg"] = None
        chat.save(update_fields=["state", "draft", "updated_at"])
        chat.draft["district_msg"] = self.send(chat.chat_id, text, markup)
        chat.save(update_fields=["draft", "updated_at"])

    def show_district_menu(self, chat: Chat, message_id: int) -> None:
        """Меняет вопрос и кнопки в том же сообщении (переход к районам города и обратно)."""
        text, markup = self.district_menu(chat)
        chat.save(update_fields=["draft", "updated_at"])
        self.quietly(self.api.edit_message_text, chat.chat_id, message_id, text, markup)

    def ask_text(self, chat: Chat) -> None:
        chat.state = State.TEXT
        chat.save(update_fields=["state", "draft", "updated_at"])
        self.send(chat.chat_id, texts.t(chat.language, "ask_text", limit=TEXT_LIMIT))

    def on_region_message(self, chat: Chat, message: dict) -> None:
        self.send(chat.chat_id, texts.t(chat.language, "use_buttons"))

    def on_text(self, chat: Chat, message: dict) -> None:
        lang = chat.language
        raw = message.get("text")
        if raw is None or raw.startswith("/"):
            self.send(chat.chat_id, texts.t(lang, "use_buttons" if chat.state == State.CONFIRM else "text_only"))
            return
        text = raw.strip()
        if len(text) < TEXT_MIN:
            self.send(chat.chat_id, texts.t(lang, "text_too_short"))
            return
        if len(text) > TEXT_LIMIT:
            self.send(chat.chat_id, texts.t(lang, "text_too_long", length=len(text), limit=TEXT_LIMIT))
            return
        chat.draft["text"] = text
        chat.state = State.CONFIRM
        self.send_summary(chat)

    def send_summary(self, chat: Chat) -> None:
        """Сводка обращения (Ф. И. О., телефон, регион, текст) с кнопками «Подтвердить» и «Отменить»."""
        lang = chat.language
        draft = chat.draft
        text = texts.t(
            lang,
            "summary",
            name=esc(draft["name"]),
            phone=esc(draft["phone"]),
            region=esc(texts.location_name(draft["region"], draft.get("district", ""), lang)),
            text=esc(draft["text"]),
        )
        key = draft["key"] = new_step_key()
        markup = inline_keyboard(
            [
                [(texts.t(lang, "confirm_yes"), f"confirm:yes:{key}")],
                [(texts.t(lang, "confirm_no"), f"confirm:no:{key}")],
            ]
        )
        previous = draft.get("summary_msg")
        if previous:
            self.later(self.api.remove_inline_keyboard, chat.chat_id, previous)
        # Сначала сохраняем шаг: даже если ответ Telegram потеряется, кнопки сводки сработают.
        draft["summary_msg"] = None
        chat.save(update_fields=["state", "draft", "updated_at"])
        draft["summary_msg"] = self.send(chat.chat_id, text, markup)
        chat.save(update_fields=["draft", "updated_at"])

    # ------------------------------------------------------------ кнопки

    def on_callback(self, callback: dict) -> None:
        message = callback.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id")
        if chat_id is None:
            self.later(self.api.answer_callback, callback["id"])
            return
        if self.group_id is not None and chat_id == self.group_id:
            self.on_review_callback(callback)
            return
        if (message.get("chat") or {}).get("type") not in (None, "private"):
            self.later(self.api.answer_callback, callback["id"])
            return

        message_id = message.get("message_id")
        action, value, key = ((callback.get("data") or "").split(":") + ["", ""])[:3]
        chat = self.get_chat(callback.get("from"), chat_id)
        draft = chat.draft or {}
        if key:
            current = key == draft.get("key")
        else:  # кнопки, отправленные до появления кодов шага
            current = message_id is not None and message_id == draft.get(STEP_MESSAGE_KEYS.get(action, ""))

        if action == "lang" and chat.state == State.LANGUAGE and current and value in texts.LANGUAGE_CODES:
            self.later(self.api.answer_callback, callback["id"])
            chat.language = value
            chat.save(update_fields=["language", "updated_at"])
            self.later(self.api.edit_message_text, chat_id, message_id, f"🌐 {esc(texts.language_label(value))}")
            self.begin(chat)
            return
        if action == "region" and chat.state == State.REGION and current and value in texts.REGION_CODES:
            self.later(self.api.answer_callback, callback["id"])
            lang = chat.language
            chat.draft["region"] = value
            chat.draft["district"] = ""
            chat.draft["city"] = ""
            chat.draft["region_msg"] = message_id
            question = texts.t(lang, "ask_region")
            region = esc(texts.region_name(value, lang))
            self.later(self.api.edit_message_text, chat_id, message_id, f"{question}\n📍 <b>{region}</b>")
            if districts.district_codes(value):
                chat.state = State.DISTRICT
                self.ask_district(chat)
            else:
                self.ask_text(chat)
            return
        if action == "district" and chat.state == State.DISTRICT and current:
            region = chat.draft.get("region", "")
            city = chat.draft.get("city", "")
            if value == BACK:
                self.later(self.api.answer_callback, callback["id"])
                if city:  # из районов города — обратно к списку региона
                    chat.draft["city"] = ""
                    self.show_district_menu(chat, message_id)
                    return
                self.later(self.api.remove_inline_keyboard, chat_id, message_id)
                chat.state = State.REGION
                self.ask_region(chat)
                return
            allowed = [*districts.city_districts(region, city), city] if city else districts.top_level_codes(region)
            if value in allowed:
                self.later(self.api.answer_callback, callback["id"])
                if not city and districts.city_districts(region, value):
                    # Город, в составе которого есть районы (Наманган): уточнить район города.
                    chat.draft["city"] = value
                    self.show_district_menu(chat, message_id)
                    return
                lang = chat.language
                chat.draft["district"] = value
                chat.draft["district_msg"] = message_id
                question = texts.t(lang, "ask_district", region=esc(texts.region_name(region, lang)))
                district = esc(districts.district_name(region, value, lang))
                self.later(self.api.edit_message_text, chat_id, message_id, f"{question}\n📍 <b>{district}</b>")
                self.ask_text(chat)
                return
        if action == "confirm" and chat.state == State.CONFIRM and current and value in ("yes", "no"):
            self.later(self.api.answer_callback, callback["id"])
            self.later(self.api.remove_inline_keyboard, chat_id, message_id)
            if value == "yes":
                self.submit(chat)
            else:
                self.begin(chat, intro=texts.t(chat.language, "restarted"))
            return
        if action == "pick" and current and chat.state not in FORM_STATES and value.isdigit():
            appeal = chat.appeals.filter(pk=int(value), status__in=Appeal.OPEN_STATUSES).first()
            if appeal is not None:
                self.later(self.api.answer_callback, callback["id"])
                self.later(
                    self.api.edit_message_text,
                    chat_id,
                    message_id,
                    texts.t(chat.language, "appeal_chosen", number=appeal.number),
                )
                self.apply_choice(chat, appeal)
                return

        # Кнопка от старого сообщения (например, после /start или повторного нажатия).
        self.later(self.api.answer_callback, callback["id"], texts.t(chat.language, "button_expired"))
        if message_id:
            self.later(self.api.remove_inline_keyboard, chat_id, message_id)

    # ------------------------------------------------------------ отправка обращения

    def submit(self, chat: Chat) -> None:
        draft = chat.draft
        if not all(draft.get(key) for key in ("name", "phone", "region", "text")):
            self.begin(chat)
            return
        with transaction.atomic():
            appeal = Appeal.objects.create(
                chat=chat,
                language=chat.language,
                full_name=draft["name"],
                phone=draft["phone"],
                region=draft["region"],
                district=draft.get("district") or "",
                text=draft["text"],
                telegram_username=chat.username,
                telegram_user_id=chat.chat_id,
            )
            chat.state = State.SENT
            chat.draft = {}
            chat.active_appeal = appeal
            chat.save(update_fields=["state", "draft", "active_appeal", "updated_at"])
        logger.info("Принято обращение №%s", appeal.pk)
        markup = {"keyboard": [[{"text": texts.t(chat.language, "new_appeal")}]], "resize_keyboard": True}
        self.send(chat.chat_id, texts.t(chat.language, "sent", number=appeal.number), markup)
        # Тема в группе создаётся после ответа заявителю; если не удалось — повторит process_pending.
        self.ensure_topic(appeal)

    # ------------------------------------------------------------ тема и карточка обращения

    def ensure_topic(self, appeal: Appeal, force: bool = False) -> bool:
        """Создаёт тему обращения в группе (с карточкой), если её ещё нет. True — тема есть."""
        if self.group_id is None:
            return False
        if appeal.topic_id and appeal.topic_group_id == self.group_id:
            return True
        now = timezone.now()
        if not force and appeal.topic_next_attempt_at and appeal.topic_next_attempt_at > now:
            return False
        name = texts.REVIEW["topic_name"].format(
            icon=texts.STATUS_ICONS[appeal.status], number=appeal.number, name=appeal.short_name
        )
        try:
            topic = self.api.create_forum_topic(self.group_id, name, TOPIC_COLORS["new"])
        except (TelegramError, TelegramNetworkError) as exc:
            attempts = appeal.topic_attempts + 1
            delay = timedelta(seconds=min(60 * 2 ** (attempts - 1), 3600))
            Appeal.objects.filter(pk=appeal.pk).update(
                topic_attempts=attempts, topic_error=short_error(exc), topic_next_attempt_at=now + delay
            )
            appeal.topic_attempts, appeal.topic_error, appeal.topic_next_attempt_at = (
                attempts,
                short_error(exc),
                now + delay,
            )
            logger.error("Не удалось создать тему для обращения №%s: %s", appeal.pk, short_error(exc))
            if attempts == 1 and not is_retryable(exc):
                self.notify_service(
                    texts.REVIEW["service_topic_failed"].format(number=appeal.number, error=esc(short_error(exc)))
                )
            return False
        recreated = appeal.topic_id is not None  # прежнюю тему удалили или сменилась группа
        appeal.topic_group_id, appeal.topic_id, appeal.card_message_id = self.group_id, topic["message_thread_id"], None
        appeal.topic_attempts, appeal.topic_error, appeal.topic_next_attempt_at = 0, "", None
        appeal.save(
            update_fields=[
                "topic_group_id",
                "topic_id",
                "card_message_id",
                "topic_attempts",
                "topic_error",
                "topic_next_attempt_at",
            ]
        )
        logger.info("Создана тема для обращения №%s", appeal.pk)
        self.send_card(appeal)
        if recreated:
            self.send(
                self.group_id, texts.REVIEW["topic_recreated"].format(number=appeal.number), thread_id=appeal.topic_id
            )
        if appeal.status != Appeal.Status.NEW:
            self.later(self.api.edit_forum_topic, self.group_id, appeal.topic_id, self.topic_title(appeal))
            if appeal.status == Appeal.Status.CLOSED:
                self.later(self.api.close_forum_topic, self.group_id, appeal.topic_id)
        else:
            link = topic_link(self.group_id, appeal.topic_id)
            self.notify_service(texts.REVIEW["service_new"].format(number=appeal.number, link=link))
        return True

    def topic_title(self, appeal: Appeal) -> str:
        return texts.REVIEW["topic_name"].format(
            icon=texts.STATUS_ICONS[appeal.status], number=appeal.number, name=appeal.short_name
        )

    def card_text(self, appeal: Appeal) -> str:
        if appeal.telegram_username:
            contact = esc(f"@{appeal.telegram_username}")
        else:
            # @имя в Telegram необязательно: без него профиль открывается по ссылке с ID.
            name = esc(appeal.chat.telegram_name[:64] or "профиль")
            contact = f'<a href="tg://user?id={appeal.telegram_user_id}">{name}</a> (без @имени)'
        telegram = f"{contact} · ID <code>{appeal.telegram_user_id}</code>"
        details = ""
        if appeal.status == Appeal.Status.IN_PROGRESS and appeal.taken_at:
            details = texts.REVIEW["card_taken"].format(
                name=esc(appeal.assigned_reviewer_name), date=self.format_date(appeal.taken_at)
            )
        elif appeal.status == Appeal.Status.CLOSED and appeal.closed_at:
            details = texts.REVIEW["card_closed"].format(
                name=esc(appeal.closed_by_name), date=self.format_date(appeal.closed_at)
            )
        return texts.REVIEW["card"].format(
            icon=texts.STATUS_ICONS[appeal.status],
            number=appeal.number,
            status=texts.STATUS_LABELS[appeal.status],
            date=self.format_date(appeal.created_at),
            name=esc(appeal.full_name),
            phone=esc(appeal.phone),
            telegram=telegram,
            region=esc(appeal.location_label),
            language=esc(appeal.language_label),
            text=esc(appeal.text),
            details=details,
        )

    @staticmethod
    def format_date(value) -> str:
        return timezone.localtime(value).strftime("%d.%m.%Y %H:%M")

    def card_markup(self, appeal: Appeal, confirm_close: bool = False) -> dict:
        r = texts.REVIEW
        pk = appeal.pk
        if confirm_close:
            return inline_keyboard(
                [[(r["btn_close_confirm"], f"rv:closeok:{pk}")], [(r["btn_cancel"], f"rv:cancel:{pk}")]]
            )
        if appeal.status == Appeal.Status.NEW:
            return inline_keyboard([[(r["btn_take"], f"rv:take:{pk}"), (r["btn_close"], f"rv:close:{pk}")]])
        if appeal.status == Appeal.Status.IN_PROGRESS:
            return inline_keyboard([[(r["btn_close"], f"rv:close:{pk}")]])
        return inline_keyboard([[(r["btn_reopen"], f"rv:reopen:{pk}")]])

    def send_card(self, appeal: Appeal) -> bool:
        """Отправляет карточку обращения в его тему и закрепляет её. False — не удалось (повторит позже)."""
        try:
            sent = self.api.send_message(
                appeal.topic_group_id, self.card_text(appeal), self.card_markup(appeal), thread_id=appeal.topic_id
            )
        except (TelegramError, TelegramNetworkError) as exc:
            logger.error("Карточка обращения №%s не отправлена: %s", appeal.pk, short_error(exc))
            if topic_problem(exc) == "missing":
                self.forget_topic(appeal)
            return False
        appeal.card_message_id = sent["message_id"]
        appeal.save(update_fields=["card_message_id"])
        self.later(self.api.pin_message, appeal.topic_group_id, appeal.card_message_id)
        return True

    def refresh_card(self, appeal: Appeal) -> None:
        """Обновляет статус в карточке и в названии темы (ошибки Telegram не мешают работе)."""
        if not appeal.topic_id or appeal.topic_group_id != self.group_id:
            return
        self.update_card(appeal)
        self.later(self.api.edit_forum_topic, self.group_id, appeal.topic_id, self.topic_title(appeal))

    def update_card(self, appeal: Appeal) -> None:
        if appeal.card_message_id and appeal.topic_group_id == self.group_id:
            self.quietly(
                self.api.edit_message_text,
                self.group_id,
                appeal.card_message_id,
                self.card_text(appeal),
                self.card_markup(appeal),
            )

    def forget_topic(self, appeal: Appeal) -> None:
        """Тему удалили вручную: при следующей отправке бот создаст новую."""
        logger.warning("Тема обращения №%s удалена или недоступна — будет создана новая", appeal.pk)
        appeal.card_message_id = None
        appeal.topic_next_attempt_at = None
        appeal.save(update_fields=["card_message_id", "topic_next_attempt_at"])
        # topic_id остаётся до создания новой темы: по нему ensure_topic понимает, что тема пересоздаётся.
        Appeal.objects.filter(pk=appeal.pk).update(topic_group_id=None)
        appeal.topic_group_id = None

    # ------------------------------------------------------------ служебная тема

    def service_thread(self) -> int | None:
        stored = TelegramBotSettings.load()
        if stored.service_topic_id and stored.service_topic_group_id == self.group_id:
            return stored.service_topic_id
        try:
            topic = self.api.create_forum_topic(self.group_id, texts.REVIEW["service_topic"])
        except (TelegramError, TelegramNetworkError) as exc:
            logger.warning("Не удалось создать тему служебных уведомлений: %s", short_error(exc))
            return None
        TelegramBotSettings.objects.filter(pk=stored.pk).update(
            service_topic_id=topic["message_thread_id"], service_topic_group_id=self.group_id
        )
        return topic["message_thread_id"]

    def notify_service(self, text: str) -> None:
        """Уведомление в тему «Служебные уведомления» (без персональных данных)."""
        if self.group_id is None:
            return
        thread = self.service_thread()
        try:
            self.api.send_message(self.group_id, text, thread_id=thread)
        except TelegramError as exc:
            if topic_problem(exc) and thread:
                TelegramBotSettings.objects.update(service_topic_id=None, service_topic_group_id=None)
                self.send(self.group_id, text, thread_id=self.service_thread())
            else:
                logger.warning("Служебное уведомление не отправлено: %s", short_error(exc))
        except TelegramNetworkError as exc:
            logger.warning("Служебное уведомление не отправлено: %s", short_error(exc))

    def notify_topic(self, appeal: Appeal, text: str, reply_to: int | None = None) -> None:
        if appeal.topic_id and appeal.topic_group_id == self.group_id:
            self.send(self.group_id, text, reply_to=reply_to, thread_id=appeal.topic_id)
        else:
            self.notify_service(text)

    # ------------------------------------------------------------ дополнения заявителя

    def replied_appeal(self, chat: Chat, reply: dict | None) -> tuple[Appeal | None, AppealMessage | None]:
        """Обращение, к которому относится сообщение бота, на которое ответил (Reply) заявитель."""
        if not reply or not reply.get("message_id"):
            return None, None
        item = (
            AppealMessage.objects.select_related("appeal__chat")
            .filter(appeal__chat=chat, applicant_msg_id=reply["message_id"])
            .exclude(sender_type=AppealMessage.Sender.APPLICANT)
            .first()
        )
        if item is not None:
            return item.appeal, item
        link = (
            MessageLink.objects.select_related("appeal__chat")
            .filter(chat_id=chat.chat_id, message_id=reply["message_id"])
            .first()
        )
        if link is not None and link.appeal.chat_id == chat.pk:
            return link.appeal, None
        return None, None

    def on_followup(self, chat: Chat, message: dict) -> None:
        open_appeals = list(chat.appeals.filter(status__in=Appeal.OPEN_STATUSES).order_by("created_at"))
        if not open_appeals:
            last = chat.appeals.order_by("-created_at").first()
            if last is None:
                self.ask_language(chat)
            else:
                markup = {"keyboard": [[{"text": texts.t(chat.language, "new_appeal")}]], "resize_keyboard": True}
                self.send(chat.chat_id, texts.t(chat.language, "closed_followup", number=last.number), markup)
            return
        if len(open_appeals) == 1:
            self.accept_followup(chat, open_appeals[0], message)
            return

        draft = chat.draft or {}
        choice = draft.get("choice") or {}
        until = choice.get("until")
        if until and until > timezone.now().isoformat():
            chosen = next((a for a in open_appeals if a.pk == choice.get("appeal")), None)
            if chosen is not None:
                self.accept_followup(chat, chosen, message)
                return
        self.ask_which_appeal(chat, open_appeals, message)

    def ask_which_appeal(self, chat: Chat, open_appeals: list[Appeal], message: dict) -> None:
        """Открыто несколько обращений: сообщение ждёт, пока заявитель выберет номер."""
        draft = chat.draft or {}
        queued = draft.get("queued") or []
        album = message.get("media_group_id")
        same_album = bool(album and queued and queued[-1].get("album") == album)
        queued.append(
            {
                "id": message["message_id"],
                "kind": message_kind(message),
                "text": message_text(message),
                "file": message_file_id(message, message_kind(message)),
                "album": album,
                "update": self.update_id,
            }
        )
        draft["queued"] = queued[-50:]
        if not same_album:
            previous = draft.get("pick_msg")
            if previous:
                self.later(self.api.remove_inline_keyboard, chat.chat_id, previous)
            key = draft["key"] = new_step_key()
            buttons = [(f"№{appeal.number}", f"pick:{appeal.pk}:{key}") for appeal in open_appeals[-12:]]
            rows = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]
            draft["pick_msg"] = None
            chat.draft = draft
            chat.save(update_fields=["draft", "updated_at"])
            draft["pick_msg"] = self.send(chat.chat_id, texts.t(chat.language, "choose_appeal"), inline_keyboard(rows))
        chat.draft = draft
        chat.save(update_fields=["draft", "updated_at"])

    def apply_choice(self, chat: Chat, appeal: Appeal) -> None:
        draft = chat.draft or {}
        queued = draft.pop("queued", [])
        draft.pop("pick_msg", None)
        draft["key"] = new_step_key()
        draft["choice"] = {"appeal": appeal.pk, "until": (timezone.now() + CHOICE_TTL).isoformat()}
        chat.draft = draft
        chat.active_appeal = appeal
        chat.save(update_fields=["draft", "active_appeal", "updated_at"])
        for entry in queued:
            self.save_and_forward(
                chat,
                appeal,
                message_id=entry["id"],
                kind=entry.get("kind") or "other",
                text=entry.get("text") or "",
                file_id=entry.get("file") or "",
                update_id=entry.get("update"),
            )

    def accept_followup(self, chat: Chat, appeal: Appeal, message: dict, reply_item: AppealMessage | None = None):
        kind = message_kind(message)
        self.save_and_forward(
            chat,
            appeal,
            message_id=message["message_id"],
            kind=kind,
            text=message_text(message),
            file_id=message_file_id(message, kind),
            update_id=self.update_id,
            reply_item=reply_item,
        )

    def save_and_forward(
        self,
        chat: Chat,
        appeal: Appeal,
        *,
        message_id: int,
        kind: str,
        text: str,
        file_id: str,
        update_id: int | None,
        reply_item: AppealMessage | None = None,
    ) -> None:
        """Сохраняет сообщение заявителя (сначала в базу) и копирует в тему. Реакций и ответов «принято» нет."""
        try:
            with transaction.atomic():
                item = AppealMessage.objects.create(
                    appeal=appeal,
                    sender_type=AppealMessage.Sender.APPLICANT,
                    sender_tg_id=chat.chat_id,
                    kind=kind,
                    file_id=file_id,
                    text=text,
                    applicant_msg_id=message_id,
                    reply_to=reply_item,
                    update_id=update_id,
                    delivery_status=AppealMessage.Delivery.PENDING,
                )
        except IntegrityError:
            logger.info("Сообщение по обращению №%s уже принято", appeal.pk)
            return
        self.deliver(item)

    # ------------------------------------------------------------ группа ответственных

    def is_reviewer(self, user_id) -> bool:
        return user_id is not None and user_id in self.reviewer_ids

    def on_group_message(self, message: dict, command: str) -> None:
        if message.get("migrate_to_chat_id"):
            self.on_group_migrated(message["migrate_to_chat_id"])
            return
        if command == "/id":
            self.reply_group_id(message)
            return
        sender = message.get("from") or {}
        anonymous = bool(message.get("sender_chat")) or sender.get("id") == ANONYMOUS_ADMIN_ID
        if (sender.get("is_bot") and not anonymous) or not has_content(message):
            return  # сообщения ботов (в том числе свои) и служебные события Telegram
        thread = message.get("message_thread_id") if message.get("is_topic_message") else None
        if not thread:
            return  # общий чат группы («General») — обычное обсуждение
        appeal = Appeal.objects.select_related("chat").filter(topic_group_id=self.group_id, topic_id=thread).first()
        if appeal is None:
            return  # служебная или созданная вручную тема

        text = message_text(message)
        kind = message_kind(message)
        reply_item = None
        reply = message.get("reply_to_message") or {}
        if reply.get("message_id") and reply["message_id"] != thread:
            reply_item = AppealMessage.objects.filter(appeal=appeal, group_msg_id=reply["message_id"]).first()
        sender_name = "Анонимный администратор группы" if anonymous else person_name(sender)
        album = str(message.get("media_group_id") or "")[:64]

        if is_internal(text) or self.album_is_internal(appeal, album):
            try:
                with transaction.atomic():
                    AppealMessage.objects.create(
                        appeal=appeal,
                        sender_type=AppealMessage.Sender.REVIEWER,
                        sender_tg_id=None if anonymous else sender.get("id"),
                        sender_name=sender_name,
                        kind=kind,
                        file_id=message_file_id(message, kind),
                        text=text,
                        is_internal=True,
                        media_group_id=album,
                        group_msg_id=message["message_id"],
                        reply_to=reply_item,
                        update_id=self.update_id,
                        delivery_status=AppealMessage.Delivery.INTERNAL,
                    )
            except IntegrityError:
                return
            if album:
                self.keep_album_internal(appeal, album, message["message_id"])
            return

        if anonymous:
            self.send(self.group_id, texts.REVIEW["anonymous"], reply_to=message["message_id"], thread_id=thread)
            return
        if not self.is_reviewer(sender.get("id")):
            self.send(
                self.group_id,
                texts.REVIEW["not_reviewer"].format(id=sender.get("id")),
                reply_to=message["message_id"],
                thread_id=thread,
            )
            return
        if appeal.status == Appeal.Status.CLOSED:
            self.send(
                self.group_id,
                texts.REVIEW["appeal_closed"].format(number=appeal.number),
                reply_to=message["message_id"],
                thread_id=thread,
            )
            return

        try:
            with transaction.atomic():
                item = AppealMessage.objects.create(
                    appeal=appeal,
                    sender_type=AppealMessage.Sender.REVIEWER,
                    sender_tg_id=sender.get("id"),
                    sender_name=sender_name,
                    kind=kind,
                    file_id=message_file_id(message, kind),
                    text=text,
                    media_group_id=album,
                    group_msg_id=message["message_id"],
                    reply_to=reply_item,
                    update_id=self.update_id,
                    delivery_status=AppealMessage.Delivery.PENDING,
                    next_attempt_at=timezone.now() + ALBUM_WAIT if album else None,
                )
                if album:
                    # Пока приходят новые части, ждёт весь альбом (см. release_albums).
                    self.waiting_albums(appeal=appeal, media_group_id=album).update(
                        next_attempt_at=item.next_attempt_at
                    )
                    return
                took = self.take_by_answer(item)
        except IntegrityError:
            return
        self.deliver(item)
        if took:
            appeal.refresh_from_db()
            self.refresh_card(appeal)

    def take_by_answer(self, item: AppealMessage) -> bool:
        """Первый ответ ответственного автоматически берёт новое обращение в работу."""
        return (
            Appeal.objects.filter(pk=item.appeal_id, status=Appeal.Status.NEW).update(
                status=Appeal.Status.IN_PROGRESS,
                assigned_reviewer_id=item.sender_tg_id,
                assigned_reviewer_name=item.sender_name,
                taken_at=timezone.now(),
            )
            > 0
        )

    # ------------------------------------------------------------ альбомы в теме

    @staticmethod
    def waiting_albums(**filters):
        """Части ответов-альбомов, которые ещё ни разу не отправлялись."""
        return AppealMessage.objects.filter(
            sender_type=AppealMessage.Sender.REVIEWER,
            delivery_status=AppealMessage.Delivery.PENDING,
            attempts=0,
            **filters,
        ).exclude(media_group_id="")

    @staticmethod
    def album_is_internal(appeal: Appeal, album: str) -> bool:
        return bool(album) and appeal.messages.filter(media_group_id=album, is_internal=True).exists()

    def keep_album_internal(self, appeal: Appeal, album: str, message_id: int) -> None:
        """Пометка «!» у одного файла делает служебным весь альбом."""
        parts = appeal.messages.filter(media_group_id=album, is_internal=False)
        parts.filter(delivery_status=AppealMessage.Delivery.PENDING).update(
            is_internal=True, delivery_status=AppealMessage.Delivery.INTERNAL, next_attempt_at=None
        )
        if parts.filter(delivery_status=AppealMessage.Delivery.SENT).exists():
            # Возможно, только если пометка пришла намного позже остальных частей.
            self.notify_topic(appeal, texts.REVIEW["album_sent"], reply_to=message_id)

    def release_albums(self, polled_at=None) -> None:
        """Отправляет заявителю альбомы, все части которых уже получены.

        polled_at — начало последнего запроса к Telegram: часть, сохранённая позже, ждёт
        следующего запроса, иначе продолжение альбома могло бы остаться в очереди Telegram.
        """
        now = timezone.now()
        ready = self.waiting_albums(next_attempt_at__lte=now, created_at__lt=polled_at or now)
        taken = {}
        for item in ready.select_related("appeal__chat", "reply_to").order_by("created_at", "pk"):
            if self.take_by_answer(item):
                taken[item.appeal_id] = item.appeal
            self.deliver(item)
        for appeal in taken.values():
            appeal.refresh_from_db()
            self.refresh_card(appeal)

    def on_group_migrated(self, new_id: int) -> None:
        """Группа стала супергруппой (например, после включения тем) и получила новый ID."""
        from django.conf import settings

        logger.warning("Группа обращений получила новый ID (стала супергруппой): %s", new_id)
        if settings.TELEGRAM_GROUP_ID is None:
            TelegramBotSettings.objects.filter(group_id=self.group_id).update(group_id=new_id)
            self.group_id = new_id
        else:
            logger.error("Замените TELEGRAM_GROUP_ID в .env на %s и перезапустите бота", new_id)

    def reply_group_id(self, message: dict) -> None:
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        sender = message.get("from") or {}
        yes, no, unknown = "✅ да", "❌ нет", "❔ неизвестно"
        admin = topics = pin = unknown
        try:
            me = self.api.get_me()
            member = self.api.get_chat_member(chat_id, me["id"])
        except (TelegramError, TelegramNetworkError, KeyError, TypeError):
            pass
        else:
            is_admin = member.get("status") in ("administrator", "creator")
            admin = yes if is_admin else no
            topics = yes if is_admin and member.get("can_manage_topics") else no
            pin = yes if is_admin and member.get("can_pin_messages") else no
        text = texts.REVIEW["group_id"].format(
            chat_id=chat_id,
            forum=yes if chat.get("is_forum") else no,
            admin=admin,
            topics=topics,
            pin=pin,
            connected=yes if chat_id == self.group_id else no,
            user_id=sender.get("id", ""),
        )
        thread = message.get("message_thread_id") if message.get("is_topic_message") else None
        self.send(chat_id, text, reply_to=message.get("message_id"), thread_id=thread)

    # ------------------------------------------------------------ кнопки карточки

    def on_review_callback(self, callback: dict) -> None:
        user = callback.get("from") or {}
        answer = callback["id"]
        if not self.is_reviewer(user.get("id")):
            self.later(self.api.answer_callback, answer, texts.REVIEW["not_reviewer_button"], True)
            return
        parts = (callback.get("data") or "").split(":")
        if len(parts) != 3 or parts[0] != "rv" or not parts[2].isdigit():
            self.later(self.api.answer_callback, answer, texts.REVIEW["button_expired"])
            return
        action, appeal_id = parts[1], int(parts[2])
        name = person_name(user)
        now = timezone.now()
        notice = None
        r = texts.REVIEW

        with transaction.atomic():
            appeal = Appeal.objects.select_for_update().select_related("chat").filter(pk=appeal_id).first()
            if appeal is None:
                self.later(self.api.answer_callback, answer, r["button_expired"])
                return
            status = appeal.status
            if action == "take":
                if status == Appeal.Status.NEW:
                    appeal.status = Appeal.Status.IN_PROGRESS
                    appeal.assigned_reviewer_id, appeal.assigned_reviewer_name, appeal.taken_at = user["id"], name, now
                    appeal.save(update_fields=["status", "assigned_reviewer_id", "assigned_reviewer_name", "taken_at"])
                    notice = self.queue_notice(appeal, "taken")
                    reply = r["taken_answer"]
                elif status == Appeal.Status.IN_PROGRESS:
                    reply = r["already_taken"].format(name=appeal.assigned_reviewer_name or "—")
                else:
                    reply = r["already_closed"]
            elif action == "close":
                if status == Appeal.Status.CLOSED:
                    reply = r["already_closed"]
                else:
                    self.later(self.api.answer_callback, answer, r["confirm_close"])
                    self.quietly(
                        self.api.edit_reply_markup,
                        self.group_id,
                        callback["message"]["message_id"],
                        self.card_markup(appeal, confirm_close=True),
                    )
                    return
            elif action == "closeok":
                if status == Appeal.Status.CLOSED:
                    reply = r["already_closed"]
                else:
                    appeal.status, appeal.closed_at, appeal.closed_by_name = Appeal.Status.CLOSED, now, name
                    if not appeal.assigned_reviewer_id:
                        appeal.assigned_reviewer_id, appeal.assigned_reviewer_name = user["id"], name
                    appeal.save(
                        update_fields=[
                            "status",
                            "closed_at",
                            "closed_by_name",
                            "assigned_reviewer_id",
                            "assigned_reviewer_name",
                        ]
                    )
                    notice = self.queue_notice(appeal, "closed")
                    reply = r["closed_answer"]
            elif action == "reopen":
                if status != Appeal.Status.CLOSED:
                    reply = r["already_open"]
                else:
                    appeal.status, appeal.closed_at, appeal.closed_by_name = Appeal.Status.IN_PROGRESS, None, ""
                    appeal.taken_at = appeal.taken_at or now
                    if not appeal.assigned_reviewer_id:
                        appeal.assigned_reviewer_id, appeal.assigned_reviewer_name = user["id"], name
                    appeal.save(
                        update_fields=[
                            "status",
                            "closed_at",
                            "closed_by_name",
                            "taken_at",
                            "assigned_reviewer_id",
                            "assigned_reviewer_name",
                        ]
                    )
                    reply = r["reopened_answer"]
            else:  # cancel и неизвестные действия — вернуть кнопки по текущему статусу
                reply = None

        self.later(self.api.answer_callback, answer, reply)
        changed = appeal.status != status
        if changed or action == "cancel" or reply in (r["already_closed"], r["already_open"]):
            self.refresh_card(appeal)
        if not changed:
            return
        logger.info("Обращение №%s: статус %s → %s", appeal.pk, status, appeal.status)
        thread = appeal.topic_id if appeal.topic_group_id == self.group_id else None
        if appeal.status == Appeal.Status.CLOSED:
            if thread:
                self.send(
                    self.group_id, r["closed_note"].format(number=appeal.number, name=esc(name)), thread_id=thread
                )
                # Если Telegram не закроет тему (нет прав, сбой), статус в базе всё равно «Закрыто».
                self.later(self.api.close_forum_topic, self.group_id, thread)
        elif status == Appeal.Status.CLOSED and thread:
            self.quietly(self.api.reopen_forum_topic, self.group_id, thread)
            self.send(self.group_id, r["reopened_note"].format(number=appeal.number, name=esc(name)), thread_id=thread)
        if notice is not None:
            self.deliver(notice)

    def queue_notice(self, appeal: Appeal, key: str) -> AppealMessage:
        """Уведомление заявителю о смене статуса: сохраняется и доставляется как любое сообщение."""
        lang = appeal.language or appeal.chat.language
        return AppealMessage.objects.create(
            appeal=appeal,
            sender_type=AppealMessage.Sender.SYSTEM,
            kind=f"notice_{key}",
            text=texts.t(lang, key, number=appeal.number),
            delivery_status=AppealMessage.Delivery.PENDING,
        )

    # ------------------------------------------------------------ доставка

    def deliver(self, item: AppealMessage) -> bool:
        if item.sender_type == AppealMessage.Sender.APPLICANT:
            return self.deliver_to_group(item)
        return self.deliver_to_applicant(item)

    def deliver_to_group(self, item: AppealMessage, retried: bool = False) -> bool:
        """Копирует сообщение заявителя в тему обращения."""
        appeal = item.appeal
        if self.group_id is None or not self.ensure_topic(appeal):
            return self.wait_for_topic(item)
        reply_to = item.reply_to.group_msg_id if item.reply_to_id and item.reply_to else None
        try:
            sent = self.api.copy_message(
                appeal.topic_group_id,
                appeal.chat.chat_id,
                item.applicant_msg_id,
                reply_to=reply_to,
                thread_id=appeal.topic_id,
            )
        except (TelegramError, TelegramNetworkError) as exc:
            problem = topic_problem(exc)
            if problem and not retried:
                if problem == "closed":
                    self.quietly(self.api.reopen_forum_topic, appeal.topic_group_id, appeal.topic_id)
                else:
                    self.forget_topic(appeal)
                return self.deliver_to_group(item, retried=True)
            if is_retryable(exc):
                return self.defer(item, short_error(exc))
            self.fail(item, short_error(exc))
            if item.kind == "text" and item.text:
                notice = texts.REVIEW["copy_failed_text"].format(error=esc(short_error(exc)), text=esc(item.text))
            else:
                notice = texts.REVIEW["copy_failed"].format(kind=item.kind, error=esc(short_error(exc)))
            self.notify_topic(appeal, notice[:4000])
            return False
        self.mark_sent(item, group_msg_id=sent["message_id"])
        return True

    def deliver_to_applicant(self, item: AppealMessage) -> bool:
        """Отправляет заявителю ответ ответственного (любого типа) или уведомление о статусе."""
        appeal = item.appeal
        client = appeal.chat.chat_id
        lang = appeal.language or appeal.chat.language
        reply_to = None
        if item.reply_to_id and item.reply_to and item.reply_to.applicant_msg_id:
            reply_to = item.reply_to.applicant_msg_id
        header = texts.t(lang, "reply_header", number=appeal.number)
        text = item.text or ""
        extra_ids = []
        try:
            if item.sender_type == AppealMessage.Sender.SYSTEM:
                markup = None
                if item.kind == "notice_closed":
                    markup = {"keyboard": [[{"text": texts.t(lang, "new_appeal")}]], "resize_keyboard": True}
                sent = self.api.send_message(client, text, markup)
            elif item.kind == "text" and len(text) <= INLINE_TEXT_MAX:
                sent = self.api.send_message(client, f"{header}\n\n{esc(text)}", reply_to=reply_to)
            elif item.kind in CAPTION_KINDS and len(header) + 2 + len(text) <= CAPTION_MAX:
                caption = f"{header}\n\n{esc(text)}" if text else header
                sent = self.api.copy_message(
                    client, self.group_id, item.group_msg_id, reply_to=reply_to, caption=caption
                )
            else:
                extra_ids.append(self.api.send_message(client, header, reply_to=reply_to)["message_id"])
                sent = self.api.copy_message(client, self.group_id, item.group_msg_id)
        except (TelegramError, TelegramNetworkError) as exc:
            if is_retryable(exc):
                return self.defer(item, short_error(exc))
            blocked = getattr(exc, "error_code", None) == 403
            self.fail(item, "заявитель заблокировал бота" if blocked else short_error(exc))
            if blocked:
                notice = texts.REVIEW["blocked"]
            else:
                notice = texts.REVIEW["failed"].format(error=esc(short_error(exc)))
            self.notify_topic(appeal, notice, reply_to=item.group_msg_id)
            return False
        for message_id in extra_ids:
            MessageLink.objects.get_or_create(chat_id=client, message_id=message_id, defaults={"appeal": appeal})
        self.mark_sent(item, applicant_msg_id=sent["message_id"])
        return True

    def wait_for_topic(self, item: AppealMessage) -> bool:
        """Темы ещё нет (группа не настроена или Telegram отказал): сообщение ждёт её, попытки не тратятся."""
        if self.group_id is not None and item.created_at < timezone.now() - MAX_RETRY_AGE:
            self.fail(item, item.appeal.topic_error or "тема обращения не создана")
            return False
        item.next_attempt_at = item.appeal.topic_next_attempt_at or timezone.now() + timedelta(seconds=60)
        item.last_error = (item.appeal.topic_error or "тема обращения ещё не создана")[:300]
        item.save(update_fields=["next_attempt_at", "last_error"])
        return False

    def mark_sent(self, item: AppealMessage, **ids) -> None:
        for name, value in ids.items():
            setattr(item, name, value)
        item.delivery_status = AppealMessage.Delivery.SENT
        item.delivered_at = timezone.now()
        item.last_error = ""
        item.next_attempt_at = None
        item.save(update_fields=[*ids, "delivery_status", "delivered_at", "last_error", "next_attempt_at"])

    def fail(self, item: AppealMessage, error: str) -> None:
        item.delivery_status = AppealMessage.Delivery.FAILED
        item.last_error = error[:300]
        item.next_attempt_at = None
        item.save(update_fields=["delivery_status", "last_error", "next_attempt_at"])
        logger.warning("Сообщение по обращению №%s не доставлено: %s", item.appeal_id, item.last_error)

    def defer(self, item: AppealMessage, error: str) -> bool:
        """Временный сбой: повторить позже (с растущей паузой), а после предела — сообщить."""
        item.attempts += 1
        item.last_error = error[:300]
        too_old = item.created_at < timezone.now() - MAX_RETRY_AGE
        if item.attempts >= MAX_ATTEMPTS or too_old:
            self.fail(item, item.last_error)
            if item.sender_type == AppealMessage.Sender.APPLICANT:
                self.notify_service(
                    texts.REVIEW["service_undelivered"].format(number=item.appeal.number, error=esc(item.last_error))
                )
            elif item.sender_type == AppealMessage.Sender.REVIEWER:
                self.notify_topic(
                    item.appeal, texts.REVIEW["gave_up"].format(error=esc(item.last_error)), reply_to=item.group_msg_id
                )
            return False
        item.next_attempt_at = timezone.now() + timedelta(seconds=min(30 * 2**item.attempts, 3600))
        item.save(update_fields=["attempts", "last_error", "next_attempt_at"])
        logger.info("Сообщение по обращению №%s: повторю позже (%s)", item.appeal_id, item.last_error)
        return False

    # ------------------------------------------------------------ фоновые повторы

    def process_pending(self) -> None:
        """Досылает то, что не удалось из-за сбоев: темы, карточки, сообщения. Вызывается периодически."""
        now = timezone.now()
        if self.group_id is not None:
            without_topic = (
                Appeal.objects.filter(status__in=Appeal.OPEN_STATUSES)
                .exclude(topic_group_id=self.group_id, topic_id__isnull=False)
                .filter(due("topic_next_attempt_at", now))
            )
            for appeal in without_topic.select_related("chat").order_by("created_at")[:TOPICS_PER_CYCLE]:
                if not self.ensure_topic(appeal):
                    break
            without_card = Appeal.objects.filter(
                topic_group_id=self.group_id, topic_id__isnull=False, card_message_id__isnull=True
            )
            for appeal in without_card.order_by("created_at")[:TOPICS_PER_CYCLE]:
                if not self.send_card(appeal):
                    break

        pending = (
            AppealMessage.objects.filter(delivery_status=AppealMessage.Delivery.PENDING)
            .filter(due("next_attempt_at", now))
            .exclude(pk__in=self.waiting_albums().values("pk"))  # их отправляет release_albums
            .select_related("appeal__chat", "reply_to")
            .order_by("created_at", "pk")
        )
        if self.group_id is None:  # группа не настроена: сообщения заявителей ждут в базе
            pending = pending.exclude(sender_type=AppealMessage.Sender.APPLICANT)
        for item in pending[:PENDING_BATCH]:
            self.deliver(item)

        ProcessedUpdate.objects.filter(processed_at__lt=now - PROCESSED_UPDATES_TTL).delete()


def due(field: str, now) -> Q:
    """Запись, у которой время следующей попытки не задано или уже наступило."""
    return Q(**{f"{field}__isnull": True}) | Q(**{f"{field}__lte": now})
