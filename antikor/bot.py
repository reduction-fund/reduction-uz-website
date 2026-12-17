"""Логика антикоррупционного бота.

Заявитель: язык → Ф. И. О. → телефон → регион → текст → проверка сводки → отправка.
После отправки всё, что заявитель пишет (текст, фото, документы, голосовые), передаётся
ответственному сотруднику как дополнение к обращению.

Сотрудник получает карточку обращения и отвечает заявителю через «Ответить» (Reply)
на карточку, на любое дополнение или на своё прежнее сообщение. Бот сам определяет,
к какому обращению относится сообщение, — по таблице MessageLink.
"""

import html
import logging
import re
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import texts
from .models import Appeal, AppealMessage, Chat, MessageLink
from .telegram import TelegramError, TelegramNetworkError

logger = logging.getLogger("antikor")

NAME_MIN, NAME_MAX = 3, 150
TEXT_MIN, TEXT_LIMIT = 10, 3000
# Длинный текст дополнения пересылается копией, чтобы не превысить лимит Telegram (4096 символов).
INLINE_TEXT_MAX = 3500
REACTION = "👍"


class State:
    IDLE = ""
    LANGUAGE = "language"
    NAME = "name"
    PHONE = "phone"
    REGION = "region"
    TEXT = "text"
    CONFIRM = "confirm"
    SENT = "sent"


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
)


def message_kind(message: dict) -> str:
    return next((kind for kind in MESSAGE_KINDS if kind in message), "other")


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


REMOVE_KEYBOARD = {"remove_keyboard": True}

# Кнопки шага проверяются по коду в callback_data, а не по номеру сообщения: если Telegram
# доставил сообщение, но ответ сервера потерялся (медленная связь), номер неизвестен,
# а кнопки всё равно должны работать. Код меняется на каждом шаге — старые кнопки не действуют.
STEP_MESSAGE_KEYS = {"lang": "lang_msg", "region": "region_msg", "confirm": "summary_msg"}


def new_step_key() -> str:
    return secrets.token_hex(3)


class AppealBot:
    def __init__(self, api, operator_chat_id: int | None, background=None):
        self.api = api
        self.operator_chat_id = operator_chat_id
        # Вызовы, результата которых заявитель не ждёт (ответ на нажатие, снять кнопки,
        # реакция), выполняются в фоне: следующий шаг приходит без задержки.
        self.background = background

    # ------------------------------------------------------------------ вход

    def handle_update(self, update: dict) -> None:
        if "message" in update:
            self.on_message(update["message"])
        elif "callback_query" in update:
            self.on_callback(update["callback_query"])

    # ------------------------------------------------------------ отправка

    def send(self, chat_id: int, text: str, markup: dict | None = None, reply_to: int | None = None) -> int | None:
        """Отправляет сообщение; ошибки (бот заблокирован, нет связи) только пишет в журнал."""
        try:
            return self.api.send_message(chat_id, text, markup, reply_to)["message_id"]
        except (TelegramError, TelegramNetworkError) as exc:
            logger.warning("Сообщение не отправлено: %s", exc)
            return None

    def quietly(self, method, *args) -> None:
        try:
            method(*args)
        except (TelegramError, TelegramNetworkError) as exc:
            logger.info("Telegram: %s", exc)

    def later(self, method, *args) -> None:
        """Необязательный вызов Telegram: в фоне, если есть пул потоков, иначе сразу."""
        if self.background is None:
            self.quietly(method, *args)
        else:
            self.background(self.quietly, method, *args)

    def link(self, chat_id: int, message_id: int | None, appeal: Appeal) -> None:
        if message_id:
            MessageLink.objects.get_or_create(chat_id=chat_id, message_id=message_id, defaults={"appeal": appeal})

    def linked_appeal(self, chat_id: int, message: dict | None) -> Appeal | None:
        if not message:
            return None
        link = (
            MessageLink.objects.select_related("appeal__chat")
            .filter(chat_id=chat_id, message_id=message.get("message_id"))
            .first()
        )
        return link.appeal if link else None

    # ------------------------------------------------------------ сообщения

    def get_chat(self, user: dict | None, chat_id: int) -> Chat:
        user = user or {}
        chat, _created = Chat.objects.get_or_create(chat_id=chat_id)
        username = (user.get("username") or "")[:64]
        name = " ".join(filter(None, [user.get("first_name"), user.get("last_name")]))[:200]
        if (chat.username, chat.telegram_name) != (username, name):
            chat.username, chat.telegram_name = username, name
            chat.save(update_fields=["username", "telegram_name", "updated_at"])
        return chat

    def on_message(self, message: dict) -> None:
        chat_info = message.get("chat") or {}
        chat_id = chat_info.get("id")
        if chat_id is None:
            return
        is_private = chat_info.get("type") == "private"
        is_operator = self.operator_chat_id is not None and chat_id == self.operator_chat_id
        if not is_private and not is_operator:
            return  # бот работает только в личных сообщениях (и в чате сотрудника)

        text = (message.get("text") or "").strip()
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""

        if command == "/id":
            language = Chat.objects.filter(chat_id=chat_id).values_list("language", flat=True).first()
            self.send(chat_id, texts.t(language, "your_id", id=chat_id))
            return

        if is_operator:
            appeal = self.linked_appeal(chat_id, message.get("reply_to_message"))
            if appeal is not None:
                self.deliver_answer(appeal, message)
                return
            if not is_private:
                return

        chat = self.get_chat(message.get("from"), chat_id)

        if command == "/start":
            self.ask_language(chat)
            return
        if text in texts.all_texts("new_appeal"):
            self.begin(chat)
            return

        # Ответ (Reply) заявителя на сообщение сотрудника — дополнение к этому обращению,
        # на каком бы шаге заявитель ни находился.
        replied_appeal = self.linked_appeal(chat_id, message.get("reply_to_message"))
        if replied_appeal is not None and replied_appeal.chat_id == chat.pk:
            self.forward_followup(chat, replied_appeal, message)
            return

        if is_operator and chat.state in (State.IDLE, State.SENT):
            self.send(chat_id, texts.OPERATOR["how_to_reply"])
            return

        handlers = {
            State.LANGUAGE: self.on_language_message,
            State.NAME: self.on_name,
            State.PHONE: self.on_phone,
            State.REGION: self.on_region_message,
            State.TEXT: self.on_text,
            State.CONFIRM: self.on_text,
            State.SENT: self.on_followup,
        }
        handler = handlers.get(chat.state)
        if handler is None:
            self.ask_language(chat)
        else:
            handler(chat, message)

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
            region=esc(texts.region_name(draft["region"], lang)),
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
        message_id = message.get("message_id")
        action, value, key = ((callback.get("data") or "").split(":") + ["", ""])[:3]
        if chat_id is None:
            self.later(self.api.answer_callback, callback["id"])
            return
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
            chat.draft["region_msg"] = message_id
            chat.state = State.TEXT
            chat.save(update_fields=["state", "draft", "updated_at"])
            question = texts.t(lang, "ask_region")
            region = esc(texts.region_name(value, lang))
            self.later(self.api.edit_message_text, chat_id, message_id, f"{question}\n📍 <b>{region}</b>")
            self.send(chat_id, texts.t(lang, "ask_text", limit=TEXT_LIMIT))
            return
        if action == "confirm" and chat.state == State.CONFIRM and current and value in ("yes", "no"):
            self.later(self.api.answer_callback, callback["id"])
            self.later(self.api.remove_inline_keyboard, chat_id, message_id)
            if value == "yes":
                self.submit(chat)
            else:
                self.begin(chat, intro=texts.t(chat.language, "restarted"))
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
                text=draft["text"],
                telegram_username=chat.username,
                telegram_user_id=chat.chat_id,
            )
            chat.state = State.SENT
            chat.draft = {}
            chat.active_appeal = appeal
            chat.save(update_fields=["state", "draft", "active_appeal", "updated_at"])
        logger.info("Принято обращение №%s", appeal.pk)
        self.send_card(appeal)
        markup = {"keyboard": [[{"text": texts.t(chat.language, "new_appeal")}]], "resize_keyboard": True}
        self.send(chat.chat_id, texts.t(chat.language, "sent", number=appeal.number), markup)

    def send_card(self, appeal: Appeal) -> bool:
        """Отправляет карточку обращения сотруднику. Возвращает False, если не удалось."""
        if not self.operator_chat_id:
            logger.warning("Не задан Telegram ID сотрудника: обращение №%s доступно только в админке", appeal.pk)
            return False
        username = f"@{appeal.telegram_username}" if appeal.telegram_username else "без имени пользователя"
        telegram = f"{esc(username)} · ID <code>{appeal.telegram_user_id}</code>"
        text = texts.OPERATOR["card"].format(
            number=appeal.number,
            date=timezone.localtime(appeal.created_at).strftime("%d.%m.%Y %H:%M"),
            name=esc(appeal.full_name),
            phone=esc(appeal.phone),
            telegram=telegram,
            region=esc(appeal.region_label),
            language=esc(appeal.language_label),
            text=esc(appeal.text),
        )
        try:
            message_id = self.api.send_message(self.operator_chat_id, text)["message_id"]
        except (TelegramError, TelegramNetworkError) as exc:
            logger.error("Карточка обращения №%s не доставлена сотруднику: %s", appeal.pk, exc)
            return False
        appeal.operator_card_message_id = message_id
        appeal.save(update_fields=["operator_card_message_id"])
        self.link(self.operator_chat_id, message_id, appeal)
        return True

    def deliver_pending_cards(self) -> None:
        """Повторно отправляет карточки, которые не удалось доставить (например, не было связи)."""
        if not self.operator_chat_id:
            return
        since = timezone.now() - timedelta(days=7)
        pending = Appeal.objects.filter(operator_card_message_id__isnull=True, created_at__gte=since)
        for appeal in pending.order_by("created_at")[:10]:
            if not self.send_card(appeal):
                break

    # ------------------------------------------------------------ переписка

    def on_followup(self, chat: Chat, message: dict) -> None:
        if chat.active_appeal is None:
            self.ask_language(chat)
            return
        self.forward_followup(chat, chat.active_appeal, message)

    def forward_followup(self, chat: Chat, appeal: Appeal, message: dict) -> None:
        """Передаёт сотруднику сообщение заявителя (любого типа) как дополнение к обращению."""
        kind = message_kind(message)
        text = message.get("text") or message.get("caption") or ""
        AppealMessage.objects.create(
            appeal=appeal, direction=AppealMessage.Direction.FROM_CITIZEN, kind=kind, text=text
        )
        op = self.operator_chat_id
        if op:
            card = appeal.operator_card_message_id
            header = texts.OPERATOR["followup"].format(number=appeal.number, name=esc(appeal.full_name))
            try:
                if kind == "text" and len(text) <= INLINE_TEXT_MAX:
                    sent = [self.api.send_message(op, f"{header}\n\n{esc(text)}", reply_to=card)]
                else:
                    sent = [self.api.send_message(op, header, reply_to=card)] if not card else []
                    sent.append(self.api.copy_message(op, chat.chat_id, message["message_id"], reply_to=card))
            except (TelegramError, TelegramNetworkError) as exc:
                logger.error("Дополнение к обращению №%s не доставлено сотруднику: %s", appeal.pk, exc)
            else:
                for item in sent:
                    self.link(op, item.get("message_id"), appeal)
        if self.background is None:
            self.acknowledge(chat.chat_id, message["message_id"], chat.language, appeal.number)
        else:
            self.background(self.acknowledge, chat.chat_id, message["message_id"], chat.language, appeal.number)

    def acknowledge(self, chat_id: int, message_id: int, language: str, number: int) -> None:
        """Отмечает дополнение реакцией 👍, а если реакции недоступны — коротким сообщением."""
        try:
            self.api.set_reaction(chat_id, message_id, REACTION)
        except (TelegramError, TelegramNetworkError):
            self.send(chat_id, texts.t(language, "followup_saved", number=number))

    def deliver_answer(self, appeal: Appeal, message: dict) -> None:
        """Пересылает заявителю ответ сотрудника (текст, фото, документ и т.д.) от имени бота."""
        op = message["chat"]["id"]
        client = appeal.chat.chat_id
        lang = appeal.language or appeal.chat.language
        header = texts.t(lang, "reply_header", number=appeal.number)
        kind = message_kind(message)
        text = message.get("text") or message.get("caption") or ""
        try:
            if kind == "text" and len(text) <= INLINE_TEXT_MAX:
                sent = [self.api.send_message(client, f"{header}\n\n{esc(text)}")]
            else:
                sent = [
                    self.api.send_message(client, header),
                    self.api.copy_message(client, op, message["message_id"]),
                ]
        except TelegramError as exc:
            key = "blocked" if exc.error_code == 403 else "failed"
            notice = texts.OPERATOR[key].format(number=appeal.number, error=esc(exc.description))
            self.send(op, notice, reply_to=message["message_id"])
            return
        except TelegramNetworkError:
            notice = texts.OPERATOR["failed"].format(
                number=appeal.number, error="нет связи с Telegram, повторите позже"
            )
            self.send(op, notice, reply_to=message["message_id"])
            return
        for item in sent:
            self.link(client, item.get("message_id"), appeal)
        AppealMessage.objects.create(appeal=appeal, direction=AppealMessage.Direction.TO_CITIZEN, kind=kind, text=text)
        self.link(op, message["message_id"], appeal)
        confirmation = self.send(
            op, texts.OPERATOR["delivered"].format(number=appeal.number), reply_to=message["message_id"]
        )
        self.link(op, confirmation, appeal)
        logger.info("Ответ по обращению №%s доставлен заявителю", appeal.pk)
