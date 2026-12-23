"""Тесты антикоррупционного Telegram-бота на поддельном Telegram API (без сети).

Тестовые данные вымышленные: «Иванов Иван Иванович», номер-образец +998 90 123 45 67.
"""

import re
import string
from datetime import timedelta

import pytest
from django.db import connection
from django.test import Client, override_settings
from django.utils import timezone

from antikor import crypto, districts, texts
from antikor.bot import BACK, TEXT_LIMIT, AppealBot, normalize_phone
from antikor.models import Appeal, AppealMessage, Chat, ProcessedUpdate, TelegramBotSettings
from antikor.telegram import TelegramError, TelegramNetworkError

GROUP = -1001234567890  # группа ответственных (супергруппа с темами)
REVIEWER = 1000  # ответственный
OUTSIDER = 1500  # участник группы, не входящий в список ответственных
CITIZEN = 2000
CITIZEN_2 = 3000
BOT_ID = 777


class FakeAPI:
    """Запоминает вызовы и выдаёт номера сообщений и тем, как настоящий Telegram."""

    def __init__(self):
        self.calls = []
        self.next_id = 500
        self.next_thread = 10
        self.fail = {}  # chat_id → исключение при отправке в этот чат
        self.fail_method = {}  # имя метода → исключение (один раз, если once)
        self.fail_once = set()
        self.lose_reply = set()  # chat_id: сообщение доставлено, но ответ Telegram потерялся
        self.updates = []
        self.updates_error = None
        self.member = {"status": "administrator", "can_manage_topics": True, "can_pin_messages": True}

    def _new_id(self):
        self.next_id += 1
        return self.next_id

    def _check(self, chat_id=None, method=None):
        if method in self.fail_method:
            exc = self.fail_method[method]
            if method in self.fail_once:
                del self.fail_method[method]
            raise exc
        if chat_id in self.fail:
            raise self.fail[chat_id]

    def send_message(self, chat_id, text, reply_markup=None, reply_to=None, thread_id=None):
        self._check(chat_id, "send_message")
        message_id = self._new_id()
        self.calls.append(("send", chat_id, text, reply_markup, reply_to, message_id, thread_id))
        if chat_id in self.lose_reply:
            raise TelegramNetworkError("TimeoutError: The read operation timed out")
        return {"message_id": message_id}

    def copy_message(self, chat_id, from_chat_id, message_id, reply_to=None, thread_id=None, caption=None):
        self._check(chat_id, "copy_message")
        new_id = self._new_id()
        self.calls.append(("copy", chat_id, from_chat_id, message_id, reply_to, new_id, thread_id, caption))
        return {"message_id": new_id}

    def edit_message_text(self, chat_id, message_id, text, reply_markup=None):
        self.calls.append(("edit", chat_id, message_id, text, reply_markup))

    def edit_reply_markup(self, chat_id, message_id, reply_markup):
        self.calls.append(("markup", chat_id, message_id, reply_markup))

    def remove_inline_keyboard(self, chat_id, message_id):
        self.calls.append(("unkeyboard", chat_id, message_id))

    def answer_callback(self, callback_id, text=None, show_alert=False):
        self.calls.append(("answer", callback_id, text))

    def set_reaction(self, chat_id, message_id, emoji):
        self._check(chat_id)
        self.calls.append(("react", chat_id, message_id, emoji))

    def create_forum_topic(self, chat_id, name, icon_color=None):
        self._check(None, "create_forum_topic")
        self.next_thread += 1
        self.calls.append(("topic", chat_id, name, self.next_thread))
        return {"message_thread_id": self.next_thread, "name": name}

    def edit_forum_topic(self, chat_id, thread_id, name):
        self.calls.append(("rename", chat_id, thread_id, name))

    def close_forum_topic(self, chat_id, thread_id):
        self._check(None, "close_forum_topic")
        self.calls.append(("close_topic", chat_id, thread_id))

    def reopen_forum_topic(self, chat_id, thread_id):
        self.calls.append(("reopen_topic", chat_id, thread_id))

    def pin_message(self, chat_id, message_id):
        self.calls.append(("pin", chat_id, message_id))

    def get_chat(self, chat_id):
        return {"id": chat_id, "type": "supergroup", "is_forum": True}

    def get_chat_member(self, chat_id, user_id):
        return self.member

    # для BotRunner
    def get_me(self):
        return {"id": BOT_ID, "username": "example_test_bot"}

    def delete_webhook(self):
        self.calls.append(("delete_webhook",))

    def set_my_commands(self, commands, language_code=None):
        self.calls.append(("commands", language_code))

    def get_updates(self, offset=None, timeout=20, limit=50):
        self.calls.append(("get_updates", offset))
        if self.updates_error:
            raise self.updates_error
        updates, self.updates = self.updates, []
        return updates

    # помощники для проверок
    def sent(self, chat_id=None):
        return [c for c in self.calls if c[0] == "send" and (chat_id is None or c[1] == chat_id)]

    def to(self, chat_id):
        """Всё, что ушло в чат (сообщения и копии)."""
        return [c for c in self.calls if c[0] in ("send", "copy") and c[1] == chat_id]

    def last_text(self, chat_id):
        return self.sent(chat_id)[-1][2]

    def last_markup(self, chat_id):
        return self.sent(chat_id)[-1][3]

    def named(self, kind):
        return [c for c in self.calls if c[0] == kind]


class Harness:
    def __init__(self, group=GROUP, reviewers=(REVIEWER,)):
        self.api = FakeAPI()
        self.bot = AppealBot(self.api, group, set(reviewers))
        self.msg_id = 0
        self.update_id = 0
        self.callback_id = 0
        self.username = "citizen"  # @имя собеседника; None — не задано в Telegram

    def message(self, chat_id, text=None, reply_to=None, chat_type="private", **extra):
        self.msg_id += 1
        message = {
            "message_id": self.msg_id,
            "chat": {"id": chat_id, "type": chat_type},
            "from": self.user(chat_id, "Тест"),
            **extra,
        }
        if text is not None:
            message["text"] = text
        if reply_to is not None:
            message["reply_to_message"] = {"message_id": reply_to}
        self.update_id += 1
        self.bot.handle_update({"update_id": self.update_id, "message": message})
        return self.msg_id

    def user(self, user_id, first_name):
        """Telegram не присылает поле username, если @имя не задано."""
        user = {"id": user_id, "first_name": first_name}
        return user | {"username": self.username} if self.username else user

    def group_message(self, appeal, text=None, sender=REVIEWER, reply_to=None, **extra):
        """Сообщение в теме обращения от участника группы."""
        self.msg_id += 1
        thread = appeal.topic_id
        message = {
            "message_id": self.msg_id,
            "chat": {"id": GROUP, "type": "supergroup", "is_forum": True},
            "from": {"id": sender, "first_name": "Сотрудник", "last_name": str(sender)},
            "message_thread_id": thread,
            "is_topic_message": True,
            # В теме каждое сообщение — «ответ» на сообщение о создании темы (id = thread).
            "reply_to_message": {"message_id": reply_to or thread},
            **extra,
        }
        if text is not None:
            message["text"] = text
        self.update_id += 1
        self.bot.handle_update({"update_id": self.update_id, "message": message})
        return self.msg_id

    def press(self, chat_id, data, message_id, user_id=None, chat_type="private"):
        """Нажимает кнопку сообщения message_id; data — её начало без кода шага ("lang:ru")."""
        data = self.button_data(message_id, data)
        self.callback_id += 1
        self.update_id += 1
        self.bot.handle_update(
            {
                "update_id": self.update_id,
                "callback_query": {
                    "id": str(self.callback_id),
                    "data": data,
                    "from": self.user(user_id or chat_id, "Сотрудник"),
                    "message": {"message_id": message_id, "chat": {"id": chat_id, "type": chat_type}},
                },
            }
        )

    def press_card(self, appeal, action, user_id=REVIEWER):
        appeal.refresh_from_db()
        self.press(GROUP, f"rv:{action}:{appeal.pk}", appeal.card_message_id, user_id=user_id, chat_type="supergroup")
        appeal.refresh_from_db()

    def button_data(self, message_id, prefix):
        for call in self.api.calls:
            if call[0] == "send" and call[5] == message_id and call[3] and "inline_keyboard" in call[3]:
                for row in call[3]["inline_keyboard"]:
                    for button in row:
                        if button["callback_data"].startswith(f"{prefix}:"):
                            return button["callback_data"]
        return prefix

    def pick_district(self, chat_id, code):
        self.press(chat_id, f"district:{code}", self.draft_message(chat_id, "district_msg"))

    def draft_message(self, chat_id, key):
        return Chat.objects.get(chat_id=chat_id).draft[key]

    def card(self, appeal):
        appeal.refresh_from_db()
        return next(c for c in self.api.sent(GROUP) if c[5] == appeal.card_message_id)

    def submit_appeal(self, chat_id=CITIZEN, lang="ru", text="Описание ситуации для проверки работы бота."):
        self.message(chat_id, "/start")
        self.press(chat_id, f"lang:{lang}", self.draft_message(chat_id, "lang_msg"))
        self.message(chat_id, "Иванов Иван Иванович")
        self.message(chat_id, "90 123 45 67")
        self.press(chat_id, "region:samarkand", self.draft_message(chat_id, "region_msg"))
        self.pick_district(chat_id, "ishtixon")
        self.message(chat_id, text)
        self.press(chat_id, "confirm:yes", self.draft_message(chat_id, "summary_msg"))
        return Appeal.objects.filter(chat__chat_id=chat_id).latest("pk")


@pytest.fixture
def h(db):
    return Harness()


# ---------------------------------------------------------------- заполнение обращения


def test_full_flow_creates_appeal_and_topic(h):
    h.message(CITIZEN, "/start")
    markup = h.api.last_markup(CITIZEN)
    labels = [row[0]["text"] for row in markup["inline_keyboard"]]
    assert labels == [label for _code, label in texts.LANGUAGES]  # 4 языка, по одной кнопке в ряд

    h.press(CITIZEN, "lang:ru", h.draft_message(CITIZEN, "lang_msg"))
    greeting = h.api.last_text(CITIZEN)
    assert "Все ваши данные конфиденциальны и не передаются третьим лицам" in greeting
    assert "укажите точные данные, чтобы мы могли связаться с вами и помочь" in greeting
    assert "Шаг 1 из 5" in greeting
    assert "Заполните, пожалуйста, 4 шага" not in greeting
    assert greeting.count("\n\n") == 2  # приветствие, конфиденциальность, шаг 1

    h.message(CITIZEN, "Иванов   Иван Иванович")
    assert h.api.last_markup(CITIZEN)["keyboard"][0][0]["request_contact"] is True

    h.message(CITIZEN, "90 123-45-67")
    region_markup = h.api.last_markup(CITIZEN)
    region_codes = [b["callback_data"] for row in region_markup["inline_keyboard"] for b in row]
    key = Chat.objects.get(chat_id=CITIZEN).draft["key"]
    assert region_codes == [f"region:{code}:{key}" for code in texts.REGION_CODES]
    assert region_codes[0].startswith("region:tashkent_city:") and region_codes[-1].startswith("region:karakalpakstan:")

    h.press(CITIZEN, "region:karakalpakstan", h.draft_message(CITIZEN, "region_msg"))
    assert "Шаг 4 из 5" in h.api.last_text(CITIZEN) and "Республика Каракалпакстан" in h.api.last_text(CITIZEN)
    district_markup = h.api.last_markup(CITIZEN)["inline_keyboard"]
    key = Chat.objects.get(chat_id=CITIZEN).draft["key"]
    assert district_markup[0] == [{"text": "г. Нукус", "callback_data": f"district:nukus_city:{key}"}]
    assert district_markup[-1][0]["text"] == "⬅️ Другой регион"
    district_labels = [b["text"] for row in district_markup[1:-1] for b in row]
    assert district_labels[0] == "Амударьинский" and "Элликкалинский" in district_labels
    assert len(district_labels) == 16

    h.pick_district(CITIZEN, "chimboy")
    assert "Чимбайский район" in h.api.named("edit")[-1][3]
    assert "Шаг 5 из 5" in h.api.last_text(CITIZEN)

    h.message(CITIZEN, "Сотрудник требует деньги за включение в список.")
    summary = h.api.last_text(CITIZEN)
    for part in ("Иванов Иван Иванович", "+998 90 123 45 67", "Республика Каракалпакстан, Чимбайский район", "требует"):
        assert part in summary
    assert "@citizen" not in summary
    buttons = [row[0]["text"] for row in h.api.last_markup(CITIZEN)["inline_keyboard"]]
    assert buttons == ["✅ Подтвердить и отправить", "✏️ Отменить и заполнить заново"]

    h.press(CITIZEN, "confirm:yes", h.draft_message(CITIZEN, "summary_msg"))
    appeal = Appeal.objects.get()
    assert (appeal.full_name, appeal.phone, appeal.region, appeal.district) == (
        "Иванов Иван Иванович",
        "+998 90 123 45 67",
        "karakalpakstan",
        "chimboy",
    )
    assert appeal.telegram_username == "citizen" and appeal.telegram_user_id == CITIZEN
    assert appeal.language == "ru"

    card = h.card(appeal)
    assert f"Обращение №{appeal.pk}" in card[2] and "Иванов Иван Иванович" in card[2]
    assert "Республика Каракалпакстан, Чимбайский район" in card[2]
    assert telegram_line(card[2]) == f"💬 <b>Telegram:</b> @citizen · ID <code>{CITIZEN}</code>"
    assert appeal.card_message_id == card[5] and card[6] == appeal.topic_id

    done = h.api.last_text(CITIZEN)
    assert done.startswith(f"✅ Ваша заявка №{appeal.pk} принята и обрабатывается.")
    assert h.api.last_markup(CITIZEN)["keyboard"][0][0]["text"] == "📝 Новое обращение"
    assert Chat.objects.get(chat_id=CITIZEN).state == "sent"


def telegram_line(card_text):
    return next(line for line in card_text.splitlines() if "Telegram:" in line)


def test_applicant_without_username_gets_profile_link_in_card(h):
    h.username = None
    appeal = h.submit_appeal()
    assert (appeal.telegram_username, appeal.telegram_user_id) == ("", CITIZEN)
    link = f'<a href="tg://user?id={CITIZEN}">Сотрудник</a>'
    assert telegram_line(h.card(appeal)[2]) == f"💬 <b>Telegram:</b> {link} (без @имени) · ID <code>{CITIZEN}</code>"

    for name, label in (("Азиз <b>&", "Азиз &lt;b&gt;&amp;"), ("", "профиль"), ("Я" * 200, "Я" * 64)):
        Chat.objects.filter(chat_id=CITIZEN).update(telegram_name=name)
        card = h.bot.card_text(Appeal.objects.get(pk=appeal.pk))
        assert f'<a href="tg://user?id={CITIZEN}">{label}</a>' in card


def test_username_is_updated_in_appeals_when_applicant_changes_it(h):
    closed = h.submit_appeal()
    h.press_card(closed, "closeok")
    other = h.submit_appeal(chat_id=CITIZEN_2)
    appeal = h.submit_appeal()

    def edits():
        return [call for call in h.api.named("edit") if call[1] == GROUP]

    for username, contact in (
        (None, f'<a href="tg://user?id={CITIZEN}">Тест</a> (без @имени)'),  # убрал @имя
        ("new_name", "@new_name"),  # задал другое
    ):
        h.api.calls.clear()
        h.username = username
        h.message(CITIZEN, "Уточнение")
        assert [call[2] for call in edits()] == [appeal.card_message_id]  # закрытое и чужое не трогает
        assert contact in telegram_line(edits()[0][3])
        assert not h.api.named("rename")
        names = dict(Appeal.objects.values_list("pk", "telegram_username"))
        assert names == {closed.pk: username or "", appeal.pk: username or "", other.pk: "citizen"}

    h.api.calls.clear()
    h.message(CITIZEN, "Ещё уточнение")
    assert not edits()  # имя прежнее — лишних запросов к Telegram нет


def test_username_change_survives_telegram_failure(h, monkeypatch):
    appeal = h.submit_appeal()

    def fail(*args):
        raise TelegramNetworkError("timed out")

    monkeypatch.setattr(h.api, "edit_message_text", fail)
    h.username = "new_name"
    h.message(CITIZEN, "Уточнение")
    appeal.refresh_from_db()
    assert appeal.telegram_username == "new_name"
    assert appeal.messages.get(sender_type="applicant").text == "Уточнение"


def test_greeting_asks_for_details_without_threatening_words(h):
    for lang in texts.LANGUAGE_CODES:
        privacy = texts.t(lang, "privacy")
        assert "🔒" in privacy and "⚠️" not in privacy
        for word in ("найти", "topa", "топа", "find"):
            assert word not in privacy.lower()


@pytest.mark.parametrize("lang", texts.LANGUAGE_CODES)
def test_flow_works_in_every_language(h, lang):
    appeal = h.submit_appeal(lang=lang)
    assert appeal.language == lang
    assert h.api.last_text(CITIZEN) == texts.t(lang, "sent", number=appeal.pk)


def test_any_first_message_offers_language_choice(h):
    h.message(CITIZEN, "Здравствуйте")
    assert h.api.last_text(CITIZEN) == texts.CHOOSE_LANGUAGE


def test_input_validation(h):
    h.message(CITIZEN, "/start")
    h.press(CITIZEN, "lang:ru", h.draft_message(CITIZEN, "lang_msg"))
    h.message(CITIZEN, "12")
    assert h.api.last_text(CITIZEN) == texts.t("ru", "bad_name")
    h.message(CITIZEN, "Иванов Иван")
    h.message(CITIZEN, "позвоните мне")
    assert h.api.last_text(CITIZEN) == texts.t("ru", "bad_phone")
    h.message(CITIZEN, None, contact={"phone_number": "998901234567", "user_id": CITIZEN})
    assert Chat.objects.get(chat_id=CITIZEN).draft["phone"] == "+998 90 123 45 67"
    h.message(CITIZEN, "Самарканд")
    assert h.api.last_text(CITIZEN) == texts.t("ru", "use_buttons")
    h.press(CITIZEN, "region:fergana", h.draft_message(CITIZEN, "region_msg"))
    h.message(CITIZEN, "Фергана")
    assert h.api.last_text(CITIZEN) == texts.t("ru", "use_buttons")
    h.pick_district(CITIZEN, "quvasoy_city")
    h.message(CITIZEN, "Коротко")
    assert h.api.last_text(CITIZEN) == texts.t("ru", "text_too_short")
    h.message(CITIZEN, "а" * (TEXT_LIMIT + 1))
    assert h.api.last_text(CITIZEN) == texts.t("ru", "text_too_long", length=TEXT_LIMIT + 1, limit=TEXT_LIMIT)
    h.message(CITIZEN, None, photo=[{"file_id": "x"}])
    assert h.api.last_text(CITIZEN) == texts.t("ru", "text_only")
    assert Chat.objects.get(chat_id=CITIZEN).state == "text"


def test_new_text_on_summary_step_replaces_draft(h):
    h.message(CITIZEN, "/start")
    h.press(CITIZEN, "lang:ru", h.draft_message(CITIZEN, "lang_msg"))
    h.message(CITIZEN, "Иванов Иван")
    h.message(CITIZEN, "+998 90 123 45 67")
    h.press(CITIZEN, "region:andijan", h.draft_message(CITIZEN, "region_msg"))
    h.pick_district(CITIZEN, "asaka")
    h.message(CITIZEN, "Первый вариант текста обращения.")
    first_summary = h.draft_message(CITIZEN, "summary_msg")
    h.message(CITIZEN, "Исправленный вариант текста обращения.")
    assert ("unkeyboard", CITIZEN, first_summary) in h.api.calls
    assert "Исправленный вариант" in h.api.last_text(CITIZEN)
    h.press(CITIZEN, "confirm:yes", first_summary)  # кнопка старой сводки больше не действует
    assert not Appeal.objects.exists()
    h.press(CITIZEN, "confirm:yes", h.draft_message(CITIZEN, "summary_msg"))
    assert Appeal.objects.get().text == "Исправленный вариант текста обращения."


def test_start_over_keeps_language_and_returns_to_name(h):
    h.message(CITIZEN, "/start")
    h.press(CITIZEN, "lang:en", h.draft_message(CITIZEN, "lang_msg"))
    h.message(CITIZEN, "John Smith")
    h.message(CITIZEN, "+44 20 7946 0958")
    h.press(CITIZEN, "region:bukhara", h.draft_message(CITIZEN, "region_msg"))
    h.pick_district(CITIZEN, "buxoro_city")
    h.message(CITIZEN, "Description of the situation.")
    h.press(CITIZEN, "confirm:no", h.draft_message(CITIZEN, "summary_msg"))
    chat = Chat.objects.get(chat_id=CITIZEN)
    assert (chat.state, chat.language, chat.draft) == ("name", "en", {})
    assert texts.t("en", "ask_name") in h.api.last_text(CITIZEN)
    assert h.api.last_text(CITIZEN).startswith(texts.t("en", "restarted"))
    assert not Appeal.objects.exists()


def test_district_step_back_button_and_stale_buttons(h):
    h.message(CITIZEN, "/start")
    h.press(CITIZEN, "lang:ru", h.draft_message(CITIZEN, "lang_msg"))
    h.message(CITIZEN, "Иванов Иван")
    h.message(CITIZEN, "+998 90 123 45 67")
    h.press(CITIZEN, "region:samarkand", h.draft_message(CITIZEN, "region_msg"))
    samarkand_msg = h.draft_message(CITIZEN, "district_msg")
    buttons = [b["text"] for row in h.api.last_markup(CITIZEN)["inline_keyboard"] for b in row]
    assert buttons[:2] == ["г. Каттакурган", "г. Самарканд"] and "Иштыханский" in buttons

    h.press(CITIZEN, "district:back", samarkand_msg)
    chat = Chat.objects.get(chat_id=CITIZEN)
    assert chat.state == "region" and ("unkeyboard", CITIZEN, samarkand_msg) in h.api.calls
    assert texts.t("ru", "ask_region") in h.api.last_text(CITIZEN)
    h.press(CITIZEN, "district:ishtixon", samarkand_msg)  # кнопка прежнего региона уже не действует
    assert Chat.objects.get(chat_id=CITIZEN).state == "region"

    h.press(CITIZEN, "region:tashkent_city", h.draft_message(CITIZEN, "region_msg"))
    h.press(CITIZEN, "district:ishtixon", h.draft_message(CITIZEN, "district_msg"))  # не из этого региона
    assert Chat.objects.get(chat_id=CITIZEN).state == "district"
    h.pick_district(CITIZEN, "yunusobod")
    h.message(CITIZEN, "Описание ситуации для проверки работы бота.")
    h.press(CITIZEN, "confirm:yes", h.draft_message(CITIZEN, "summary_msg"))
    appeal = Appeal.objects.get()
    assert (appeal.region, appeal.district) == ("tashkent_city", "yunusobod")
    assert appeal.location_label == "город Ташкент, Юнусабадский район"
    assert appeal.district_label == "Юнусабадский район"


def start_form(h, region):
    h.message(CITIZEN, "/start")
    h.press(CITIZEN, "lang:ru", h.draft_message(CITIZEN, "lang_msg"))
    h.message(CITIZEN, "Иванов Иван")
    h.message(CITIZEN, "+998 90 123 45 67")
    h.press(CITIZEN, f"region:{region}", h.draft_message(CITIZEN, "region_msg"))
    return h.draft_message(CITIZEN, "district_msg")


def last_keyboard(h, message_id):
    """Кнопки сообщения: из последней правки, а если правок не было — из отправки."""
    for call in reversed(h.api.calls):
        if call[0] == "edit" and call[2] == message_id and call[4]:
            return call[4]["inline_keyboard"]
        if call[0] == "send" and call[5] == message_id:
            return call[3]["inline_keyboard"]
    return []


def press_in(h, message_id, code):
    data = next(
        b["callback_data"]
        for row in last_keyboard(h, message_id)
        for b in row
        if b["callback_data"].startswith(f"district:{code}:")
    )
    h.callback_id += 1
    h.update_id += 1
    h.bot.handle_update(
        {
            "update_id": h.update_id,
            "callback_query": {
                "id": str(h.callback_id),
                "data": data,
                "from": {"id": CITIZEN},
                "message": {"message_id": message_id, "chat": {"id": CITIZEN, "type": "private"}},
            },
        }
    )
    return data


def test_namangan_city_districts_are_chosen_inside_the_city(h):
    """Давлатабадский и Янги Наманганский районы — в составе г. Наманган: выбираются после города."""
    msg = start_form(h, "namangan")
    top = [b["text"] for row in last_keyboard(h, msg) for b in row]
    assert top[0] == "г. Наманган" and "Давлатабадский" not in top and "Янги Наманганский" not in top
    assert "Наманганский" in top  # Наманганский район области — отдельный пункт

    press_in(h, msg, "namangan_city")
    assert Chat.objects.get(chat_id=CITIZEN).state == "district"
    edit = h.api.named("edit")[-1]
    assert edit[2] == msg and edit[3].startswith("<b>Шаг 4 из 5.</b> Город Наманган: выберите район.")
    sub = [b["text"] for row in last_keyboard(h, msg) for b in row]
    assert sub == ["Давлатабадский район", "Янги Наманганский район", "Другая часть города", "⬅️ Назад"]

    old = press_in(h, msg, "back")  # назад — снова список области в том же сообщении
    assert [b["text"] for row in last_keyboard(h, msg) for b in row] == top
    h.press(CITIZEN, old.rsplit(":", 1)[0], msg)  # кнопка «Назад» уже неактуальна
    assert Chat.objects.get(chat_id=CITIZEN).state == "district"

    press_in(h, msg, "namangan_city")
    press_in(h, msg, "davlatobod")
    assert "Давлатабадский район (г. Наманган)" in h.api.named("edit")[-1][3]
    h.message(CITIZEN, "Описание ситуации для проверки работы бота.")
    assert "Наманганская область, Давлатабадский район (г. Наманган)" in h.api.last_text(CITIZEN)
    h.press(CITIZEN, "confirm:yes", h.draft_message(CITIZEN, "summary_msg"))
    appeal = Appeal.objects.get()
    assert (appeal.region, appeal.district) == ("namangan", "davlatobod")
    assert "Наманганская область, Давлатабадский район (г. Наманган)" in h.card(appeal)[2]


def test_namangan_other_part_of_city_and_forged_buttons(h):
    msg = start_form(h, "namangan")
    key = Chat.objects.get(chat_id=CITIZEN).draft["key"]
    h.press(CITIZEN, f"district:davlatobod:{key}", msg)  # район города — только после выбора города
    assert Chat.objects.get(chat_id=CITIZEN).state == "district"
    assert Chat.objects.get(chat_id=CITIZEN).draft.get("district") == ""
    press_in(h, msg, "namangan_city")
    key = Chat.objects.get(chat_id=CITIZEN).draft["key"]
    h.press(CITIZEN, f"district:chust:{key}", msg)  # район области в меню города не действует
    assert Chat.objects.get(chat_id=CITIZEN).state == "district"
    press_in(h, msg, "namangan_city")  # «Другая часть города»
    h.message(CITIZEN, "Описание ситуации для проверки работы бота.")
    h.press(CITIZEN, "confirm:yes", h.draft_message(CITIZEN, "summary_msg"))
    appeal = Appeal.objects.get()
    assert (appeal.district, appeal.location_label) == ("namangan_city", "Наманганская область, город Наманган")


@pytest.mark.parametrize(
    ("region", "code", "label"),
    [
        ("karakalpakstan", "bozatov", "Бозатауский район"),
        ("kashkadarya", "kokdala", "Кукдалинский район"),
        ("kashkadarya", "shahrisabz_city", "город Шахрисабз"),
        ("khorezm", "tuproqqala", "Тупроккалинский район"),
        ("khorezm", "xiva_city", "город Хива"),
        ("tashkent_city", "yangihayot", "Янгихаётский район"),
        ("navoi", "gozgon_city", "город Газган"),
        ("tashkent_region", "nurafshon_city", "город Нурафшон"),
        ("tashkent_region", "ohangaron_city", "город Ахангаран"),
        ("tashkent_region", "yangiyol_city", "город Янгиюль"),
        ("andijan", "boston", "Бустонский район"),
    ],
)
def test_new_districts_and_cities_are_saved(h, region, code, label):
    msg = start_form(h, region)
    press_in(h, msg, code)
    h.message(CITIZEN, "Описание ситуации для проверки работы бота.")
    h.press(CITIZEN, "confirm:yes", h.draft_message(CITIZEN, "summary_msg"))
    appeal = Appeal.objects.get()
    appeal.refresh_from_db()
    assert (appeal.region, appeal.district, appeal.district_label) == (region, code, label)
    assert label in h.card(appeal)[2]


def test_every_district_and_city_can_be_stored(db):
    chat = Chat.objects.create(chat_id=CITIZEN, language="ru")
    count = 0
    for region in texts.REGION_CODES:
        for code, _kind, names in districts.districts(region):
            appeal = Appeal.objects.create(
                chat=chat,
                language="ru",
                full_name="Тест",
                phone="+998 90 000 00 00",
                region=region,
                district=code,
                text="т",
            )
            appeal.refresh_from_db()
            assert appeal.district == code and appeal.district_label == names["ru"][1]
            assert appeal.location_label.startswith(texts.region_name(region, "ru") + ", ")
            count += 1
    assert count == 177 + 31
    assert (
        max(len(code) for r in texts.REGION_CODES for code in districts.district_codes(r))
        <= Appeal._meta.get_field("district").max_length
    )


def test_appeals_without_or_with_unknown_district_still_display(db):
    chat = Chat.objects.create(chat_id=CITIZEN, language="ru")
    old = Appeal.objects.create(chat=chat, language="ru", full_name="Т", phone="+998", region="samarkand", text="т")
    assert (old.district_label, old.location_label) == ("—", "Самаркандская область")
    gone = Appeal.objects.create(
        chat=chat, language="ru", full_name="Т", phone="+998", region="samarkand", district="removed_code", text="т"
    )
    assert gone.district_label == "removed_code"  # код сохраняется и виден, даже если пункт убран из справочника


def test_draft_from_before_district_step_is_still_accepted(h):
    """Заявитель выбрал регион до обновления бота: обращение принимается без района."""
    h.message(CITIZEN, "/start")
    h.press(CITIZEN, "lang:ru", h.draft_message(CITIZEN, "lang_msg"))
    h.message(CITIZEN, "Иванов Иван")
    h.message(CITIZEN, "+998 90 123 45 67")
    chat = Chat.objects.get(chat_id=CITIZEN)
    chat.state = "text"
    chat.draft = {**chat.draft, "region": "navoi"}
    chat.save()
    h.message(CITIZEN, "Описание ситуации для проверки работы бота.")
    assert "📍 Регион: Навоийская область\n" in h.api.last_text(CITIZEN)
    h.press(CITIZEN, "confirm:yes", h.draft_message(CITIZEN, "summary_msg"))
    appeal = Appeal.objects.get()
    assert (appeal.region, appeal.district, appeal.district_label) == ("navoi", "", "—")


@pytest.mark.parametrize(
    ("lang", "button", "full"),
    [
        ("uz-latn", "Iştixon", "Iştixon tumani"),
        ("uz-cyrl", "Иштихон", "Иштихон тумани"),
        ("en", "Ishtykhan", "Ishtykhan district"),
    ],
)
def test_district_names_in_other_languages(lang, button, full):
    names = dict((code, n) for code, _kind, n in districts.districts("samarkand"))
    assert names["ishtixon"][lang] == (button, full)
    assert districts.district_name("samarkand", "samarqand_city", "uz-latn") == "Samarqand şahri"
    assert districts.district_name("fergana", "qoqon_city", "uz-latn") == "Qöqon şahri"
    assert districts.district_name("fergana", "qoqon_city", "en") == "Kokand city"
    assert districts.district_name("tashkent_region", "quyichirchiq", "uz-latn") == "Quyi Çirçiq tumani"


# Узбекские названия по действующим актам Президента (ПП-48 и ПП-49 от 05.02.2026 и др.)
# там, где SIAT пишет иначе; см. docs/ADMINISTRATIVE_DIVISIONS.md, разделы 5.1–5.2.
@pytest.mark.parametrize(
    ("region", "code", "latin", "cyrillic", "ru"),
    [
        ("tashkent_region", "quyichirchiq", "Quyi Çirçiq", "Қуйи Чирчиқ", "Куйичирчикский"),
        ("tashkent_region", "ortachirchiq", "Örta Çirçiq", "Ўрта Чирчиқ", "Уртачирчикский"),
        ("tashkent_region", "yuqorichirchiq", "Yuqori Çirçiq", "Юқори Чирчиқ", "Юкоричирчикский"),
        ("karakalpakstan", "ellikqala", "Ellikqalʼa", "Элликқалъа", "Элликкалинский"),
        ("andijan", "marhamat", "Marhamat", "Марҳамат", "Мархаматский"),
        ("samarkand", "toyloq", "Toyloq", "Тойлоқ", "Тайлякский"),
        ("khorezm", "hazorasp", "Hazorasp", "Ҳазорасп", "Хазараспский"),
    ],
)
def test_district_spelling_follows_normative_acts(region, code, latin, cyrillic, ru):
    assert districts.district_name(region, code, "uz-latn") == f"{latin} tumani"
    assert districts.district_name(region, code, "uz-cyrl") == f"{cyrillic} тумани"
    assert districts.district_name(region, code, "ru") == f"{ru} район"


# Число районов по данным Национального комитета по статистике (SIAT, показатель 2.01.01.0036,
# 2026 год) и число городов областного (республиканского) подчинения.
OFFICIAL_COUNTS = {
    "karakalpakstan": (16, 1),
    "andijan": (14, 2),
    "bukhara": (11, 2),
    "jizzakh": (12, 1),
    "kashkadarya": (14, 2),
    "navoi": (8, 3),
    "namangan": (13, 1),
    "samarkand": (14, 2),
    "surkhandarya": (14, 1),
    "syrdarya": (8, 3),
    "tashkent_region": (15, 7),
    "fergana": (15, 4),
    "khorezm": (11, 2),
    "tashkent_city": (12, 0),
}


def test_district_counts_match_official_statistics():
    for region, (district_count, city_count) in OFFICIAL_COUNTS.items():
        kinds = [kind for _code, kind, _names in districts.districts(region)]
        assert (kinds.count(districts.DISTRICT), kinds.count(districts.CITY)) == (district_count, city_count), region
    assert sum(d for d, _c in OFFICIAL_COUNTS.values()) == 177
    assert sum(c for _d, c in OFFICIAL_COUNTS.values()) == 31


def test_new_districts_and_cities_are_present():
    for region, code in [
        ("karakalpakstan", "bozatov"),
        ("kashkadarya", "kokdala"),
        ("kashkadarya", "shahrisabz_city"),
        ("namangan", "davlatobod"),
        ("namangan", "yangi_namangan"),
        ("khorezm", "tuproqqala"),
        ("khorezm", "xiva_city"),
        ("tashkent_city", "yangihayot"),
        ("andijan", "boston"),
        ("navoi", "gozgon_city"),
        ("tashkent_region", "nurafshon_city"),
    ]:
        assert code in districts.district_codes(region), (region, code)
    assert "boz" not in districts.district_codes("andijan")  # Бозский район переименован в Бустонский


def test_district_names_are_unique_within_region():
    for region in texts.REGION_CODES:
        for lang in texts.LANGUAGE_CODES:
            labels = [label for row in districts.district_rows(region, lang) for label, _code in row]
            assert len(labels) == len(set(labels)), (region, lang)


def test_districts_cover_every_region():
    assert set(districts.DATA) == set(texts.REGION_CODES)
    for region in texts.REGION_CODES:
        codes = districts.district_codes(region)
        assert codes and len(codes) == len(set(codes)) and BACK not in codes, region
        assert all(len(f"district:{code}:abcdef".encode()) <= 64 for code in codes)


def test_stale_button_is_rejected(h):
    h.message(CITIZEN, "/start")
    old = h.draft_message(CITIZEN, "lang_msg")
    h.message(CITIZEN, "/start")
    h.press(CITIZEN, "lang:ru", old)
    assert h.api.calls[-2] == ("answer", str(h.callback_id), texts.t(None, "button_expired"))
    assert Chat.objects.get(chat_id=CITIZEN).state == "language"


def test_buttons_work_when_telegram_reply_is_lost(h):
    """Сообщение доставлено, но ответ Telegram не дошёл до сервера: кнопки всё равно работают."""
    h.message(CITIZEN, "/start")
    h.api.lose_reply.add(CITIZEN)
    h.message(CITIZEN, "/start")  # выбор языка «потерялся»
    language_msg = h.api.sent(CITIZEN)[-1][5]
    assert h.draft_message(CITIZEN, "lang_msg") is None
    h.press(CITIZEN, "lang:ru", language_msg)
    h.message(CITIZEN, "Иванов Иван")
    h.message(CITIZEN, "+998 90 123 45 67")
    h.press(CITIZEN, "region:jizzakh", h.api.sent(CITIZEN)[-1][5])
    h.press(CITIZEN, "district:zomin", h.api.sent(CITIZEN)[-1][5])
    h.message(CITIZEN, "Описание ситуации для проверки работы бота.")
    summary_msg = h.api.sent(CITIZEN)[-1][5]
    assert h.draft_message(CITIZEN, "summary_msg") is None
    h.press(CITIZEN, "confirm:yes", summary_msg)
    appeal = Appeal.objects.get()
    assert (appeal.region, appeal.district, appeal.full_name) == ("jizzakh", "zomin", "Иванов Иван")
    assert h.api.sent(GROUP), "карточка ушла в группу"


def test_buttons_of_old_format_still_work(h):
    """Кнопки, отправленные до обновления (без кода шага), проверяются по номеру сообщения."""
    h.message(CITIZEN, "/start")
    message_id = h.draft_message(CITIZEN, "lang_msg")
    h.callback_id += 1
    h.update_id += 1
    h.bot.handle_update(
        {
            "update_id": h.update_id,
            "callback_query": {
                "id": str(h.callback_id),
                "data": "lang:uz-latn",
                "from": {"id": CITIZEN},
                "message": {"message_id": message_id, "chat": {"id": CITIZEN, "type": "private"}},
            },
        }
    )
    chat = Chat.objects.get(chat_id=CITIZEN)
    assert (chat.state, chat.language) == ("name", "uz-latn")


def test_secondary_calls_run_in_background(db):
    queued = []
    api = FakeAPI()
    bot = AppealBot(api, GROUP, {REVIEWER}, background=lambda fn, *args: queued.append((fn, args)))
    bot.handle_update(
        {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": CITIZEN, "type": "private"},
                "from": {"id": CITIZEN},
                "text": "/start",
            },
        }
    )
    sent = api.sent(CITIZEN)[-1]
    data = sent[3]["inline_keyboard"][0][0]["callback_data"]
    bot.handle_update(
        {
            "update_id": 2,
            "callback_query": {
                "id": "1",
                "data": data,
                "from": {"id": CITIZEN},
                "message": {"message_id": sent[5], "chat": {"id": CITIZEN, "type": "private"}},
            },
        }
    )
    assert not any(c[0] in ("answer", "edit") for c in api.calls)  # ответ на нажатие не задерживает шаг
    assert "Шаг 1 из 5" in api.last_text(CITIZEN) or "1/5" in api.last_text(CITIZEN)
    for fn, args in queued:
        fn(*args)
    assert any(c[0] == "answer" for c in api.calls) and any(c[0] == "edit" for c in api.calls)


def test_group_chats_are_ignored_and_id_command_works(h):
    h.message(-5000, "/start", chat_type="group")
    assert h.api.calls == []
    h.message(CITIZEN, "/id")
    assert h.api.last_text(CITIZEN) == f"Ваш Telegram ID: <code>{CITIZEN}</code>"


def test_html_in_user_input_is_escaped(h):
    appeal = h.submit_appeal(text="<b>Жирный</b> текст & <script>alert(1)</script>")
    card = h.card(appeal)[2]
    assert "&lt;script&gt;" in card and "<script>" not in card
    assert appeal.text.startswith("<b>")  # в базе хранится как есть


# ---------------------------------------------------------------- тема обращения в группе


def test_appeal_creates_topic_with_pinned_card_and_buttons(h):
    appeal = h.submit_appeal()
    assert appeal.status == Appeal.Status.NEW
    topic = h.api.named("topic")[0]
    assert topic[1] == GROUP
    assert topic[2] == f"🆕 Обращение №{appeal.pk} | Иванов И.И."
    assert "+998" not in topic[2] and "90 123" not in topic[2]  # телефона в названии темы нет
    assert (appeal.topic_group_id, appeal.topic_id) == (GROUP, topic[3])

    card = h.card(appeal)
    assert card[6] == appeal.topic_id
    for part in (f"Обращение №{appeal.pk}", "Иванов Иван Иванович", "+998 90 123 45 67", "@citizen", "Самаркандская"):
        assert part in card[2]
    buttons = [b["text"] for row in card[3]["inline_keyboard"] for b in row]
    assert buttons == ["🟡 Взять в работу", "✅ Закрыть обращение"]
    assert ("pin", GROUP, appeal.card_message_id) in h.api.calls
    # Служебная тема: ссылка на новое обращение без персональных данных
    service = TelegramBotSettings.load().service_topic_id
    notice = next(c for c in h.api.sent(GROUP) if c[6] == service)
    assert f"https://t.me/c/1234567890/{appeal.topic_id}" in notice[2]
    assert "Иванов" not in notice[2] and "+998" not in notice[2]


def test_topic_failure_keeps_appeal_and_retries(h):
    h.api.fail_method["create_forum_topic"] = TelegramError("Bad Request: not enough rights to create a topic", 400)
    appeal = h.submit_appeal()
    appeal.refresh_from_db()
    assert appeal.topic_id is None and "not enough rights" in appeal.topic_error
    assert h.api.last_text(CITIZEN) == texts.t("ru", "sent", number=appeal.pk)  # заявитель получил подтверждение

    h.message(CITIZEN, "Дополнение, пока темы нет")
    item = appeal.messages.get()
    assert item.delivery_status == AppealMessage.Delivery.PENDING

    del h.api.fail_method["create_forum_topic"]
    Appeal.objects.filter(pk=appeal.pk).update(topic_next_attempt_at=None)
    AppealMessage.objects.update(next_attempt_at=None)
    h.bot.process_pending()
    appeal.refresh_from_db()
    item.refresh_from_db()
    assert appeal.topic_id and appeal.card_message_id
    assert item.delivery_status == AppealMessage.Delivery.SENT and item.group_msg_id


def test_appeal_without_group_is_saved_and_gets_topic_later(db):
    h = Harness(group=None)
    appeal = h.submit_appeal()
    h.message(CITIZEN, "Дополнение до настройки группы")
    assert appeal.messages.get().delivery_status == AppealMessage.Delivery.PENDING
    assert not h.api.named("topic")

    h.bot.group_id = GROUP
    AppealMessage.objects.update(next_attempt_at=None)
    h.bot.process_pending()
    appeal.refresh_from_db()
    assert appeal.topic_id and appeal.messages.get().delivery_status == AppealMessage.Delivery.SENT


# ---------------------------------------------------------------- заявитель → тема


@pytest.mark.parametrize(
    "content",
    [
        {"text": "Это было 5 декабря, в районном отделе."},
        {"photo": [{"file_id": "small"}, {"file_id": "big"}], "caption": "Фото квитанции"},
        {"document": {"file_id": "doc"}},
        {"voice": {"file_id": "voice"}},
        {"video": {"file_id": "video"}},
        {"audio": {"file_id": "audio"}},
    ],
)
def test_applicant_followups_of_any_type_are_copied_to_topic(h, content):
    appeal = h.submit_appeal()
    text = content.pop("text", None)
    before = len(h.api.to(CITIZEN))
    message_id = h.message(CITIZEN, text, **content)
    copy = h.api.named("copy")[-1]
    assert copy[1:4] == (GROUP, CITIZEN, message_id) and copy[6] == appeal.topic_id
    item = appeal.messages.get()
    assert (item.sender_type, item.applicant_msg_id, item.group_msg_id) == ("applicant", message_id, copy[5])
    assert item.delivery_status == AppealMessage.Delivery.SENT
    if "photo" in content:
        assert item.file_id == "big" and item.text == "Фото квитанции"
    assert not h.api.named("react")  # бот не ставит реакций
    assert len(h.api.to(CITIZEN)) == before  # и не отвечает «принято»


def test_album_parts_are_all_copied(h):
    appeal = h.submit_appeal()
    ids = [h.message(CITIZEN, None, photo=[{"file_id": f"p{i}"}], media_group_id="album1") for i in range(3)]
    copied = [c[3] for c in h.api.named("copy") if c[6] == appeal.topic_id]
    assert copied == ids


def test_messages_during_new_form_are_not_intercepted(h):
    appeal = h.submit_appeal()
    h.message(CITIZEN, "📝 Новое обращение")
    h.message(CITIZEN, "Петров Пётр")  # это шаг «Ф. И. О.» нового обращения, а не дополнение
    assert not appeal.messages.exists()
    assert Chat.objects.get(chat_id=CITIZEN).state == "phone"


def test_several_open_appeals_ask_which_one(h):
    first = h.submit_appeal(text="Первое обращение: описание ситуации.")
    second = h.submit_appeal(text="Второе обращение: описание ситуации.")
    m1 = h.message(CITIZEN, None, photo=[{"file_id": "a"}], media_group_id="alb")
    m2 = h.message(CITIZEN, None, photo=[{"file_id": "b"}], media_group_id="alb")
    assert not AppealMessage.objects.exists()  # ждут выбора
    prompts = [c for c in h.api.sent(CITIZEN) if c[2] == texts.t("ru", "choose_appeal")]
    assert len(prompts) == 1  # альбом — один вопрос
    labels = [b["text"] for row in prompts[0][3]["inline_keyboard"] for b in row]
    assert labels == [f"№{first.pk}", f"№{second.pk}"]

    h.press(CITIZEN, f"pick:{first.pk}", prompts[0][5])
    assert list(first.messages.values_list("applicant_msg_id", flat=True)) == [m1, m2]
    assert not second.messages.exists()
    # Следующее сообщение в ближайшие минуты — в то же обращение, без повторного вопроса
    m3 = h.message(CITIZEN, "Ещё одно уточнение")
    assert first.messages.filter(applicant_msg_id=m3).exists()


def test_reply_to_answer_goes_to_that_appeal(h):
    first = h.submit_appeal(text="Первое обращение: описание ситуации.")
    h.group_message(first, "Вопрос по первому обращению")
    question = h.api.sent(CITIZEN)[-1][5]
    second = h.submit_appeal(text="Второе обращение: описание ситуации.")
    m = h.message(CITIZEN, "Ответ на вопрос по первому", reply_to=question)
    item = first.messages.get(applicant_msg_id=m)
    copy = h.api.named("copy")[-1]
    reviewer_msg = first.messages.get(sender_type="reviewer")
    assert copy[6] == first.topic_id and copy[4] == reviewer_msg.group_msg_id  # ответом на вопрос в теме
    assert item.reply_to == reviewer_msg
    assert not second.messages.exists()


# ---------------------------------------------------------------- тема → заявитель


def test_reviewer_reply_reaches_applicant(h):
    appeal = h.submit_appeal()
    gm = h.group_message(appeal, "Уточните, пожалуйста, дату и место.")
    answer = h.api.sent(CITIZEN)[-1]
    assert answer[2] == f"💬 Ответ по обращению №{appeal.pk}:\n\nУточните, пожалуйста, дату и место."
    assert not any(c[0] == "react" and c[1] == GROUP for c in h.api.calls)  # на сообщения сотрудников — без реакций
    item = appeal.messages.get()
    assert (item.sender_type, item.sender_tg_id, item.group_msg_id, item.applicant_msg_id) == (
        "reviewer",
        REVIEWER,
        gm,
        answer[5],
    )
    assert item.delivery_status == "sent" and item.delivered_at
    appeal.refresh_from_db()
    assert appeal.status == Appeal.Status.IN_PROGRESS  # первый ответ берёт обращение в работу
    assert appeal.assigned_reviewer_id == REVIEWER


def test_reviewer_reply_to_applicant_message_is_threaded(h):
    appeal = h.submit_appeal()
    original = h.message(CITIZEN, "Это было 5 декабря.")
    copied = appeal.messages.get().group_msg_id
    h.group_message(appeal, "Спасибо, а во сколько?", reply_to=copied)
    assert h.api.sent(CITIZEN)[-1][4] == original  # у заявителя — ответом на его сообщение


def test_reviewer_media_reply_is_copied_with_caption(h):
    appeal = h.submit_appeal()
    gm = h.group_message(appeal, None, document={"file_id": "doc"}, caption="Образец заявления")
    copy = h.api.named("copy")[-1]
    assert copy[1:4] == (CITIZEN, GROUP, gm)
    assert copy[7] == f"💬 Ответ по обращению №{appeal.pk}:\n\nОбразец заявления"
    gm = h.group_message(appeal, None, sticker={"file_id": "s"})  # без подписи — заголовок отдельно
    assert h.api.sent(CITIZEN)[-1][2] == f"💬 Ответ по обращению №{appeal.pk}:"
    assert h.api.named("copy")[-1][3] == gm


def test_only_reviewers_can_answer(h):
    appeal = h.submit_appeal()
    before = len(h.api.to(CITIZEN))
    gm = h.group_message(appeal, "Ответ постороннего", sender=OUTSIDER)
    assert len(h.api.to(CITIZEN)) == before
    hint = h.api.sent(GROUP)[-1]
    assert hint[4] == gm and hint[6] == appeal.topic_id
    assert "вы не указаны как ответственный" in hint[2] and str(OUTSIDER) in hint[2]
    assert not appeal.messages.exists()


def test_anonymous_admin_is_asked_to_disable_anonymity(h):
    appeal = h.submit_appeal()
    before = len(h.api.to(CITIZEN))
    h.group_message(appeal, "Анонимный ответ", sender=1087968824, sender_chat={"id": GROUP, "type": "supergroup"})
    assert len(h.api.to(CITIZEN)) == before
    assert "Анонимность" in h.api.last_text(GROUP)


@pytest.mark.parametrize("note", ["!проверить по базе", "#comment позвонить завтра", "#Comment: важно"])
def test_internal_notes_are_saved_but_not_sent(h, note):
    appeal = h.submit_appeal()
    before = len(h.api.to(CITIZEN))
    gm = h.group_message(appeal, note, sender=OUTSIDER)  # заметки может оставить любой участник группы
    assert len(h.api.to(CITIZEN)) == before
    assert not any(c[0] == "react" and c[2] == gm for c in h.api.calls)
    item = appeal.messages.get()
    assert item.is_internal and item.delivery_status == AppealMessage.Delivery.INTERNAL and item.text == note


def test_service_messages_and_general_topic_are_ignored(h):
    appeal = h.submit_appeal()
    calls = len(h.api.calls)
    h.group_message(appeal, None, pinned_message={"message_id": 1})
    h.message(GROUP, "Обсуждение в общем чате", chat_type="supergroup")
    assert len(h.api.calls) == calls and not appeal.messages.exists()


# ---------------------------------------------------------------- ответы и заметки альбомом


def album_part(h, appeal, n, caption=None, album="alb", **extra):
    content = {"document": {"file_id": f"d{n}"}, "media_group_id": album, **extra}
    if caption is not None:
        content["caption"] = caption
    return h.group_message(appeal, None, **content)


def release_albums(h):
    """Прошло несколько секунд: новых частей альбома нет."""
    AppealBot.waiting_albums().update(next_attempt_at=timezone.now() - timedelta(seconds=1))
    h.bot.release_albums()


@pytest.mark.parametrize("marked", [0, 1, 2])
@pytest.mark.parametrize("mark", ["! служебно", "#comment для коллег", " !"])
def test_internal_mark_on_any_part_keeps_whole_album_in_group(h, marked, mark):
    appeal = h.submit_appeal()
    before = len(h.api.to(CITIZEN))
    for n in range(3):
        album_part(h, appeal, n, mark if n == marked else None)
    release_albums(h)
    h.bot.process_pending()
    assert len(h.api.to(CITIZEN)) == before  # заявитель не получил ни одного файла
    assert set(appeal.messages.values_list("is_internal", "delivery_status")) == {(True, "internal")}
    assert appeal.messages.count() == 3
    appeal.refresh_from_db()
    assert appeal.status == Appeal.Status.NEW  # заметка не берёт обращение в работу


def test_album_reply_waits_and_reaches_applicant_in_order(h):
    appeal = h.submit_appeal()
    before = len(h.api.to(CITIZEN))
    ids = [album_part(h, appeal, n, "Ответ с приложениями" if n == 0 else None) for n in range(3)]
    h.bot.release_albums()  # последняя часть пришла только что
    h.bot.process_pending()
    assert len(h.api.to(CITIZEN)) == before

    release_albums(h)
    copies = [c for c in h.api.named("copy") if c[1] == CITIZEN]
    assert [c[3] for c in copies] == ids
    assert copies[0][7].endswith("Ответ с приложениями")
    assert set(appeal.messages.values_list("delivery_status", flat=True)) == {"sent"}
    appeal.refresh_from_db()
    assert appeal.status == Appeal.Status.IN_PROGRESS and appeal.assigned_reviewer_id == REVIEWER
    release_albums(h)
    h.bot.process_pending()
    assert len([c for c in h.api.named("copy") if c[1] == CITIZEN]) == 3  # повторно не отправляется


def test_new_part_prolongs_waiting_of_the_album(h):
    appeal = h.submit_appeal()
    album_part(h, appeal, 0)
    AppealBot.waiting_albums().update(next_attempt_at=timezone.now() - timedelta(seconds=1))
    album_part(h, appeal, 1)
    h.bot.release_albums()
    assert not [c for c in h.api.named("copy") if c[1] == CITIZEN]


def test_albums_and_appeals_do_not_affect_each_other(h):
    first = h.submit_appeal()
    second = h.submit_appeal(chat_id=CITIZEN_2)
    album_part(h, first, 0, "! заметка", album="one")
    public = album_part(h, first, 1, "Ответ", album="two")
    other = album_part(h, second, 2, "Ответ", album="one")  # совпавший номер альбома в другой теме
    single = h.group_message(first, "Обычный ответ")
    assert "Обычный ответ" in h.api.last_text(CITIZEN)  # отдельные сообщения не ждут
    release_albums(h)
    assert [c[3] for c in h.api.named("copy") if c[1] == CITIZEN] == [public]
    assert [c[3] for c in h.api.named("copy") if c[1] == CITIZEN_2] == [other]
    assert first.messages.get(group_msg_id=single).delivery_status == "sent"


def test_album_of_outsider_is_not_sent(h):
    appeal = h.submit_appeal()
    before = len(h.api.to(CITIZEN))
    for n in range(2):
        album_part(h, appeal, n, sender=OUTSIDER)
    release_albums(h)
    assert len(h.api.to(CITIZEN)) == before and not appeal.messages.exists()


def test_late_internal_mark_is_reported(h):
    appeal = h.submit_appeal()
    album_part(h, appeal, 0)
    release_albums(h)
    late = album_part(h, appeal, 1, "! служебно")
    notice = h.api.sent(GROUP)[-1]
    assert notice[2] == texts.REVIEW["album_sent"] and notice[4] == late


def test_album_is_retried_after_network_failure(h):
    appeal = h.submit_appeal()
    album_part(h, appeal, 0)
    h.api.fail[CITIZEN] = TelegramNetworkError("timeout")
    release_albums(h)
    item = appeal.messages.get()
    assert item.delivery_status == "pending" and item.attempts == 1
    del h.api.fail[CITIZEN]
    AppealMessage.objects.update(next_attempt_at=None)
    h.bot.process_pending()
    item.refresh_from_db()
    assert item.delivery_status == "sent"


def test_runner_waits_for_the_rest_of_the_album(db, monkeypatch):
    """Альбом разделён между двумя ответами Telegram, «!» — во втором: ничего не уходит заявителю."""
    from antikor import bot as bot_module
    from antikor.runner import ALBUM_POLL_TIMEOUT, BotRunner

    monkeypatch.setattr(bot_module, "ALBUM_WAIT", timedelta(0))  # срок ожидания истекает сразу
    h = Harness()
    appeal = h.submit_appeal()
    stored = TelegramBotSettings.load()
    stored.token, stored.group_id, stored.reviewer_ids = VALID_TOKEN, GROUP, str(REVIEWER)
    stored.save()

    def part(update_id, caption=None):
        message = {
            "message_id": update_id,
            "chat": {"id": GROUP, "type": "supergroup", "is_forum": True},
            "from": {"id": REVIEWER, "first_name": "Сотрудник"},
            "message_thread_id": appeal.topic_id,
            "is_topic_message": True,
            "media_group_id": "split",
            "document": {"file_id": str(update_id)},
        }
        if caption:
            message["caption"] = caption
        return {"update_id": update_id, "message": message}

    batches = [[part(9001)], [part(9002, "! служебно")], []]
    timeouts = []

    def get_updates(offset=None, timeout=20, limit=50):
        timeouts.append(timeout)
        return batches.pop(0) if batches else []

    h.api.get_updates = get_updates
    before = len(h.api.to(CITIZEN))
    runner = BotRunner(api_factory=lambda token: h.api, idle_wait=0)
    runner.run(max_steps=3)
    assert len(h.api.to(CITIZEN)) == before
    assert timeouts[:3] == [runner.poll_timeout, ALBUM_POLL_TIMEOUT, runner.poll_timeout]
    assert set(appeal.messages.values_list("delivery_status", flat=True)) == {"internal"}


def test_runner_sends_complete_album(db, monkeypatch):
    from antikor import bot as bot_module
    from antikor.runner import BotRunner

    h = Harness()
    appeal = h.submit_appeal()
    monkeypatch.setattr(bot_module, "ALBUM_WAIT", timedelta(0))
    ids = [album_part(h, appeal, n) for n in range(2)]  # бот перезапущен: части уже в базе
    stored = TelegramBotSettings.load()
    stored.token, stored.group_id, stored.reviewer_ids = VALID_TOKEN, GROUP, str(REVIEWER)
    stored.save()
    BotRunner(api_factory=lambda token: h.api, idle_wait=0).run(max_steps=1)
    assert [c[3] for c in h.api.named("copy") if c[1] == CITIZEN] == ids


# ---------------------------------------------------------------- статусы


def test_take_in_work_is_idempotent(h):
    appeal = h.submit_appeal()
    h.press_card(appeal, "take")
    assert appeal.status == Appeal.Status.IN_PROGRESS and appeal.assigned_reviewer_id == REVIEWER
    assert appeal.taken_at is not None
    assert h.api.last_text(CITIZEN) == texts.t("ru", "taken", number=appeal.pk)
    edit = h.api.named("edit")[-1]
    assert edit[2] == appeal.card_message_id and "В работе" in edit[3]
    assert [b["text"] for row in edit[4]["inline_keyboard"] for b in row] == ["✅ Закрыть обращение"]
    assert h.api.named("rename")[-1][3].startswith("🟡 Обращение")

    notices = len(h.api.sent(CITIZEN))
    h.press_card(appeal, "take")
    assert len(h.api.sent(CITIZEN)) == notices  # повторное нажатие ничего не меняет
    assert h.api.named("answer")[-1][2].startswith("Уже в работе")


def test_close_requires_confirmation_and_notifies_applicant(h):
    appeal = h.submit_appeal()
    h.press_card(appeal, "close")
    assert appeal.status == Appeal.Status.NEW  # сначала — подтверждение
    markup = h.api.named("markup")[-1][3]
    assert [b["callback_data"] for row in markup["inline_keyboard"] for b in row] == [
        f"rv:closeok:{appeal.pk}",
        f"rv:cancel:{appeal.pk}",
    ]
    h.press_card(appeal, "cancel")
    assert appeal.status == Appeal.Status.NEW

    h.press_card(appeal, "closeok")
    assert appeal.status == Appeal.Status.CLOSED and appeal.closed_at and appeal.closed_by_name
    assert h.api.last_text(CITIZEN) == (
        f"✅ Ваше обращение №{appeal.pk} рассмотрено и закрыто. Если у вас возник новый вопрос, "
        "вы можете подать новое обращение через команду /start"
    )
    assert ("close_topic", GROUP, appeal.topic_id) in h.api.calls
    assert h.api.named("rename")[-1][3].startswith("✅ Обращение")
    notice = appeal.messages.get(sender_type="system", kind="notice_closed")
    assert notice.delivery_status == "sent"

    sent = len(h.api.sent(CITIZEN))
    h.press_card(appeal, "closeok")  # повторное нажатие
    assert len(h.api.sent(CITIZEN)) == sent
    assert appeal.messages.filter(kind="notice_closed").count() == 1


def test_close_survives_close_topic_failure(h):
    appeal = h.submit_appeal()
    h.api.fail_method["close_forum_topic"] = TelegramError("Bad Request: not enough rights", 400)
    h.press_card(appeal, "closeok")
    assert appeal.status == Appeal.Status.CLOSED  # статус в базе сохранён


def test_non_reviewer_cannot_press_card_buttons(h):
    appeal = h.submit_appeal()
    h.press_card(appeal, "closeok", user_id=OUTSIDER)
    assert appeal.status == Appeal.Status.NEW
    assert h.api.named("answer")[-1][2] == texts.REVIEW["not_reviewer_button"]


def test_closed_appeal_rejects_messages_and_can_be_reopened(h):
    appeal = h.submit_appeal()
    h.press_card(appeal, "closeok")
    copies = len(h.api.named("copy"))

    h.message(CITIZEN, "Ещё одно сообщение после закрытия")
    assert len(h.api.named("copy")) == copies  # в тему не передано
    assert h.api.last_text(CITIZEN) == texts.t("ru", "closed_followup", number=appeal.pk)
    assert h.api.last_markup(CITIZEN)["keyboard"][0][0]["text"] == "📝 Новое обращение"

    before = len(h.api.to(CITIZEN))
    h.group_message(appeal, "Ответ в закрытую тему")
    assert len(h.api.to(CITIZEN)) == before
    assert "закрыто" in h.api.last_text(GROUP)

    h.press_card(appeal, "reopen")
    assert appeal.status == Appeal.Status.IN_PROGRESS and appeal.closed_at is None
    assert ("reopen_topic", GROUP, appeal.topic_id) in h.api.calls
    h.group_message(appeal, "Продолжаем переписку")
    assert "Продолжаем переписку" in h.api.last_text(CITIZEN)


# ---------------------------------------------------------------- надёжность


def test_duplicate_update_is_processed_once(h):
    appeal = h.submit_appeal()
    update = {
        "update_id": 99999,
        "message": {
            "message_id": 4242,
            "chat": {"id": CITIZEN, "type": "private"},
            "from": {"id": CITIZEN},
            "text": "Одно и то же сообщение",
        },
    }
    h.bot.handle_update(update)
    h.bot.handle_update(update)
    assert appeal.messages.count() == 1
    assert len([c for c in h.api.named("copy") if c[3] == 4242]) == 1
    assert ProcessedUpdate.objects.filter(update_id=99999).exists()


def test_same_telegram_message_is_not_saved_twice(h):
    appeal = h.submit_appeal()
    message = {"message_id": 4243, "chat": {"id": CITIZEN, "type": "private"}, "from": {"id": CITIZEN}, "text": "Раз"}
    h.bot.handle_update({"update_id": 1001, "message": message})
    h.bot.handle_update({"update_id": 1002, "message": message})  # другое update_id, то же сообщение
    assert appeal.messages.count() == 1


def test_blocked_applicant_is_reported_in_topic(h):
    appeal = h.submit_appeal()
    h.api.fail[CITIZEN] = TelegramError("Forbidden: bot was blocked by the user", 403)
    gm = h.group_message(appeal, "Ответ")
    notice = h.api.sent(GROUP)[-1]
    assert notice[2] == texts.REVIEW["blocked"] and notice[4] == gm and notice[6] == appeal.topic_id
    item = appeal.messages.get()
    assert item.delivery_status == AppealMessage.Delivery.FAILED and "заблокировал" in item.last_error


def test_network_failure_is_retried_then_reported(h):
    appeal = h.submit_appeal()
    h.api.fail[CITIZEN] = TelegramNetworkError("timeout")
    h.group_message(appeal, "Ответ при сбое связи")
    item = appeal.messages.get()
    assert item.delivery_status == "pending" and item.attempts == 1 and item.next_attempt_at

    del h.api.fail[CITIZEN]
    h.bot.process_pending()  # пауза ещё не прошла
    item.refresh_from_db()
    assert item.delivery_status == "pending"
    AppealMessage.objects.update(next_attempt_at=timezone.now() - timedelta(seconds=1))
    h.bot.process_pending()
    item.refresh_from_db()
    assert item.delivery_status == "sent" and "Ответ при сбое связи" in h.api.last_text(CITIZEN)

    # Если связи нет слишком долго — сообщение помечается недоставленным, ответственному сообщается
    h.api.fail[CITIZEN] = TelegramNetworkError("timeout")
    gm = h.group_message(appeal, "Второй ответ")
    AppealMessage.objects.filter(group_msg_id=gm).update(
        created_at=timezone.now() - timedelta(hours=25), next_attempt_at=None
    )
    h.bot.process_pending()
    failed = appeal.messages.get(group_msg_id=gm)
    assert failed.delivery_status == "failed"
    assert "не доставлено" in h.api.last_text(GROUP)


def test_deleted_topic_is_recreated(h):
    appeal = h.submit_appeal()
    old_topic = appeal.topic_id
    h.api.fail_method["copy_message"] = TelegramError("Bad Request: message thread not found", 400)
    h.api.fail_once.add("copy_message")
    h.message(CITIZEN, "Сообщение после удаления темы")
    appeal.refresh_from_db()
    assert appeal.topic_id != old_topic and appeal.card_message_id
    item = appeal.messages.get()
    assert item.delivery_status == "sent"
    assert any(texts.REVIEW["topic_recreated"].format(number=appeal.pk) == c[2] for c in h.api.sent(GROUP))


def test_manually_closed_topic_is_reopened_for_open_appeal(h):
    appeal = h.submit_appeal()
    h.api.fail_method["copy_message"] = TelegramError("Bad Request: TOPIC_CLOSED", 400)
    h.api.fail_once.add("copy_message")
    h.message(CITIZEN, "Сообщение в закрытую вручную тему")
    assert ("reopen_topic", GROUP, appeal.topic_id) in h.api.calls
    assert appeal.messages.get().delivery_status == "sent"


def test_logs_do_not_contain_personal_data(h, caplog):
    caplog.set_level("INFO", logger="antikor")
    appeal = h.submit_appeal()
    h.api.fail[CITIZEN] = TelegramError("Forbidden: bot was blocked by the user", 403)
    h.group_message(appeal, "Секретный ответ")
    for secret in ("Иванов", "+998", "Описание ситуации", "Секретный ответ"):
        assert secret not in caplog.text


# ---------------------------------------------------------------- /id в группе


def test_id_command_in_group_reports_setup(h):
    h.message(-100555, "/id", chat_type="supergroup")  # группа ещё не подключена
    reply = h.api.last_text(-100555)
    assert "<code>-100555</code>" in reply and "Право «Управление темами»: ✅ да" in reply
    assert "Группа подключена к боту: ❌ нет" in reply
    h.message(-5000, "привет", chat_type="group")
    assert not h.api.sent(-5000)  # в чужих группах бот молчит


def test_group_migration_updates_settings(h):
    stored = TelegramBotSettings.load()
    stored.group_id = GROUP
    stored.save()
    h.message(GROUP, None, chat_type="group", migrate_to_chat_id=-1009999)
    assert TelegramBotSettings.load().group_id == -1009999 and h.bot.group_id == -1009999


# ---------------------------------------------------------------- шифрование


def _raw(table, column, pk):
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {column} FROM {table} WHERE id = %s", [pk])  # noqa: S608 — тестовые имена
        return cursor.fetchone()[0]


def test_personal_data_is_encrypted_in_database(h):
    appeal = h.submit_appeal()
    h.message(CITIZEN, "Дополнение с подробностями")
    for column in ("full_name", "phone", "text"):
        raw = _raw("antikor_appeal", column, appeal.pk)
        assert raw.startswith("enc:v1:") and "Иванов" not in raw and "998" not in raw
    assert _raw("antikor_appealmessage", "text", appeal.messages.get().pk).startswith("enc:v1:")
    chat = Chat.objects.get(chat_id=CITIZEN)
    assert _raw("antikor_chat", "draft", chat.pk).startswith("enc:v1:")
    appeal.refresh_from_db()
    assert appeal.full_name == "Иванов Иван Иванович"  # в Python — открытый текст


def test_legacy_plaintext_is_readable_and_lookalike_text_is_encrypted(h):
    appeal = h.submit_appeal()
    with connection.cursor() as cursor:
        cursor.execute("UPDATE antikor_appeal SET full_name = %s WHERE id = %s", ["Старая запись", appeal.pk])
    appeal.refresh_from_db()
    assert appeal.full_name == "Старая запись"
    appeal.full_name = "enc:v1:поддельный текст"
    appeal.save(update_fields=["full_name"])
    appeal.refresh_from_db()
    assert appeal.full_name == "enc:v1:поддельный текст"


def test_key_rotation_and_wrong_key(h, settings):
    from django.core.management import call_command

    appeal = h.submit_appeal()
    old_key = settings.ANTIKOR_ENCRYPTION_KEY
    new_key = crypto.generate_key()
    settings.ANTIKOR_ENCRYPTION_KEY, settings.ANTIKOR_ENCRYPTION_OLD_KEYS = new_key, [old_key]
    appeal.refresh_from_db()
    assert appeal.phone == "+998 90 123 45 67"  # прежний ключ ещё читается
    call_command("antikor_encryption", "rotate", verbosity=0)

    settings.ANTIKOR_ENCRYPTION_OLD_KEYS = []
    appeal.refresh_from_db()
    assert appeal.phone == "+998 90 123 45 67"  # всё перешифровано новым ключом
    call_command("antikor_encryption", "check", verbosity=0)

    settings.ANTIKOR_ENCRYPTION_KEY = crypto.generate_key()  # чужой ключ
    with pytest.raises(crypto.DecryptionError):
        Appeal.objects.get(pk=appeal.pk)


def test_missing_or_bad_key_fails_system_check(settings):
    from antikor.checks import encryption_key_check

    assert encryption_key_check(None) == []
    settings.ANTIKOR_ENCRYPTION_KEY = ""
    assert [e.id for e in encryption_key_check(None)] == ["antikor.E001"]
    settings.ANTIKOR_ENCRYPTION_KEY = "not-a-fernet-key"
    errors = encryption_key_check(None)
    assert errors[0].id == "antikor.E001" and "not-a-fernet-key" not in errors[0].msg


# ---------------------------------------------------------------- тексты


def _placeholders(text):
    return {name for _lit, name, _spec, _conv in string.Formatter().parse(text) if name}


def test_texts_are_complete_in_every_language():
    reference = texts.TEXTS[texts.DEFAULT_LANGUAGE]
    for lang in texts.LANGUAGE_CODES:
        assert set(texts.TEXTS[lang]) == set(reference), lang
        for key, value in reference.items():
            assert _placeholders(texts.TEXTS[lang][key]) == _placeholders(value), (lang, key)
        for code in texts.REGION_CODES:
            assert texts.region_button(code, lang) and texts.region_name(code, lang)
            for _code, _kind, names in districts.districts(code):
                assert all(names[lang]), (lang, code, names)


def test_button_labels_fit_on_a_phone_screen():
    """Кнопки во всю ширину — до 32 символов (с эмодзи), кнопки регионов (по две в ряд) — до 17."""
    for lang in texts.LANGUAGE_CODES:
        for key in ("confirm_yes", "confirm_no", "new_appeal", "share_phone"):
            assert len(texts.t(lang, key)) <= 32, (lang, key)
        for code in texts.REGION_CODES:
            assert len(texts.region_button(code, lang)) <= 17, (lang, code)
            for row in districts.district_rows(code, lang):
                for label, _code in row:
                    assert len(label) <= (17 if len(row) == 2 else 32), (lang, code, label)
        assert len(texts.t(lang, "back_to_regions")) <= 32
        for key in ("other_city_part", "back"):
            assert len(texts.t(lang, key)) <= 32, (lang, key)
        for row in districts.city_district_rows("namangan", "namangan_city", lang):
            assert len(row) == 1 and len(row[0][0]) <= 32, (lang, row)
    assert all(len(label) <= 26 for _code, label in texts.LANGUAGES)


def test_longest_card_fits_telegram_limit(h):
    appeal = h.submit_appeal(text="ж" * TEXT_LIMIT)
    Appeal.objects.filter(pk=appeal.pk).update(full_name="Ф" * 150)
    appeal.refresh_from_db()
    h.bot.send_card(appeal)
    card = h.api.sent(GROUP)[-1][2]
    visible = re.sub(r"<[^>]+>", "", card)
    assert len(visible) < 4096
    # Закрытое обращение с самыми длинными именами ответственного тоже помещается
    Appeal.objects.filter(pk=appeal.pk).update(
        status="closed", closed_at=timezone.now(), closed_by_name="Ш" * 200, telegram_username="u" * 64
    )
    appeal.refresh_from_db()
    assert len(re.sub(r"<[^>]+>", "", h.bot.card_text(appeal))) < 4096


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("901234567", "+998 90 123 45 67"),
        ("+998 (90) 123-45-67", "+998 90 123 45 67"),
        ("8 (90) 123-45-67", "+998 90 123 45 67"),
        ("998901234567", "+998 90 123 45 67"),
        ("+7 912 345 67 89", "+79123456789"),
        ("12345", None),
        ("позвоните", None),
        ("+998 90 123 45 67 доб. 5", None),
    ],
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


# ---------------------------------------------------------------- настройки и запуск


def _settings_form(data, user):
    from wagtail.contrib.settings.views import get_setting_edit_handler

    instance = TelegramBotSettings.load()
    form_class = get_setting_edit_handler(TelegramBotSettings).get_form_class()
    return form_class(data, instance=instance, for_user=user)


VALID_TOKEN = "123456789:AAH" + "x" * 32


def test_settings_form_checks_and_keeps_token(db, monkeypatch, django_user_model):
    from antikor import forms

    user = django_user_model.objects.create_superuser("admin", "admin@example.com", "x")
    monkeypatch.setattr(forms.TelegramAPI, "get_me", lambda self: {"username": "checked_bot"})

    form = _settings_form({"enabled": "on", "token": "not-a-token"}, user)
    assert not form.is_valid() and "token" in form.errors

    form = _settings_form(
        {"enabled": "on", "token": VALID_TOKEN, "group_id": str(GROUP), "reviewer_ids": "1000; 2000 1000"}, user
    )
    assert form.is_valid(), form.errors
    form.save()
    stored = TelegramBotSettings.load()
    assert (stored.token, stored.bot_username, stored.group_id) == (VALID_TOKEN, "checked_bot", GROUP)
    assert stored.reviewer_ids == "1000, 2000" and stored.reviewer_id_list == [1000, 2000]
    assert VALID_TOKEN not in form.as_div()  # токен не выводится обратно в форму

    form = _settings_form({"enabled": "on", "token": "", "reviewer_ids": "1000"}, user)
    assert form.is_valid(), form.errors
    form.save()
    assert TelegramBotSettings.load().token == VALID_TOKEN  # пустое поле не стирает токен

    def rejected(self):
        raise TelegramError("Unauthorized", 401)

    monkeypatch.setattr(forms.TelegramAPI, "get_me", rejected)
    form = _settings_form({"enabled": "on", "token": VALID_TOKEN.replace("x", "y")}, user)
    assert not form.is_valid()

    form = _settings_form({"enabled": "on", "token": "", "clear_token": "on", "bot_username": "checked_bot"}, user)
    assert form.is_valid(), form.errors
    form.save()
    stored = TelegramBotSettings.load()
    assert stored.token == ""
    assert stored.bot_username == "checked_bot"  # ссылка на бота на сайте остаётся


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Jamgarma_antikor_bot", "Jamgarma_antikor_bot"),
        ("@Jamgarma_antikor_bot", "Jamgarma_antikor_bot"),
        ("https://t.me/Jamgarma_antikor_bot", "Jamgarma_antikor_bot"),
        ("t.me/Jamgarma_antikor_bot/", "Jamgarma_antikor_bot"),
        ("", ""),
    ],
)
def test_settings_form_accepts_bot_username_before_token(db, django_user_model, raw, expected):
    user = django_user_model.objects.create_superuser("admin", "admin@example.com", "x")
    form = _settings_form({"enabled": "on", "token": "", "bot_username": raw}, user)
    assert form.is_valid(), form.errors
    form.save()
    stored = TelegramBotSettings.load()
    assert stored.bot_username == expected
    assert stored.bot_url == (f"https://t.me/{expected}" if expected else "")


@pytest.mark.parametrize("raw", ["not a bot", "Jamgarma_antikor", "https://example.com/x_bot", "ab_bot!"])
def test_settings_form_rejects_bad_bot_username(db, django_user_model, raw):
    user = django_user_model.objects.create_superuser("admin", "admin@example.com", "x")
    form = _settings_form({"enabled": "on", "token": "", "bot_username": raw}, user)
    assert not form.is_valid() and "bot_username" in form.errors


def test_settings_form_validates_group_and_reviewers(db, django_user_model):
    user = django_user_model.objects.create_superuser("admin", "admin@example.com", "x")
    form = _settings_form({"enabled": "on", "token": "", "group_id": "-5000"}, user)
    assert not form.is_valid() and "group_id" in form.errors
    form = _settings_form({"enabled": "on", "token": "", "reviewer_ids": "123, @ivanov"}, user)
    assert not form.is_valid() and "reviewer_ids" in form.errors


def test_runner_processes_updates_and_uses_admin_settings(db):
    from antikor.runner import BotRunner

    stored = TelegramBotSettings.load()
    stored.token, stored.group_id, stored.reviewer_ids = VALID_TOKEN, GROUP, str(REVIEWER)
    stored.save()
    api = FakeAPI()
    api.updates = [
        {"update_id": 41, "message": {"message_id": 1, "chat": {"id": CITIZEN, "type": "private"}, "text": "/start"}}
    ]
    runner = BotRunner(api_factory=lambda token: api, idle_wait=0)
    runner.run(max_steps=2)
    assert ("delete_webhook",) in api.calls
    assert TelegramBotSettings.load().bot_username == "example_test_bot"
    assert api.last_text(CITIZEN) == texts.CHOOSE_LANGUAGE
    assert runner.offset == 42
    assert ("get_updates", 42) in api.calls
    assert runner.checked_group == GROUP


def test_runner_survives_conflict_and_missing_token(db, caplog):
    from antikor.runner import BotRunner

    runner = BotRunner(api_factory=lambda token: FakeAPI(), idle_wait=0)
    runner.run(max_steps=1)  # токена нет — просто ждёт
    assert "Токен бота не задан" in caplog.text

    stored = TelegramBotSettings.load()
    stored.token = VALID_TOKEN
    stored.save()
    api = FakeAPI()
    api.updates_error = TelegramError("Conflict: terminated by other getUpdates request", 409)
    runner = BotRunner(api_factory=lambda token: api, idle_wait=0)
    runner.wait = lambda seconds: None
    runner.run(max_steps=2)
    assert "уже используется другой копией бота" in caplog.text


def test_runner_warns_about_bad_group_setup(db, caplog):
    from antikor.runner import BotRunner

    stored = TelegramBotSettings.load()
    stored.token, stored.group_id = VALID_TOKEN, GROUP
    stored.save()
    api = FakeAPI()
    api.member = {"status": "member"}
    runner = BotRunner(api_factory=lambda token: api, idle_wait=0)
    runner.run(max_steps=1)
    assert "нет права «Управление темами»" in caplog.text
    assert "Не заданы Telegram ID ответственных" in caplog.text


@override_settings(
    TELEGRAM_BOT_TOKEN="999:" + "z" * 35,
    TELEGRAM_GROUP_ID=-1004242,
    TELEGRAM_REVIEWER_IDS=[11, 12],
    TELEGRAM_OPERATOR_CHAT_ID=13,
)
def test_environment_overrides_admin_settings(db):
    from antikor.runner import load_config

    stored = TelegramBotSettings.load()
    stored.token, stored.group_id, stored.reviewer_ids = VALID_TOKEN, GROUP, str(REVIEWER)
    stored.save()
    config = load_config()
    assert (config.token, config.group_id) == ("999:" + "z" * 35, -1004242)
    assert config.reviewer_ids == frozenset({11, 12, 13})


# ---------------------------------------------------------------- админка


def test_appeals_are_read_only_in_admin(h, django_user_model):
    from django.contrib.auth.models import Group, Permission
    from django.urls import reverse

    appeal = h.submit_appeal()
    h.message(CITIZEN, "Дополнение заявителя")
    h.group_message(appeal, "!служебная заметка")
    admin = django_user_model.objects.create_superuser("admin", "admin@example.com", "x")
    client = Client()
    client.force_login(admin)
    index = client.get(reverse("antikor_appeals:index"))
    assert index.status_code == 200 and "Иванов Иван Иванович" in index.content.decode()
    inspect = client.get(reverse("antikor_appeals:inspect", args=[appeal.pk]))
    page = inspect.content.decode()
    assert inspect.status_code == 200 and "Иванов Иван Иванович" in page
    assert "Дополнение заявителя" in page and "Служебная заметка" in page and "служебная заметка" in page
    assert client.get(reverse("antikor_appeals:add")).status_code in (302, 403)
    assert client.get(reverse("antikor_appeals:edit", args=[appeal.pk])).status_code in (302, 403)

    # Без права view_personal_data персональные данные скрыты
    viewer = django_user_model.objects.create_user("viewer", "viewer@example.com", "x")
    group = Group.objects.create(name="Антикоррупция-тест")
    group.permissions.add(
        Permission.objects.get(codename="access_admin"), Permission.objects.get(codename="view_appeal")
    )
    viewer.groups.add(group)
    client.force_login(viewer)
    for url in (reverse("antikor_appeals:index"), reverse("antikor_appeals:inspect", args=[appeal.pk])):
        page = client.get(url).content.decode()
        assert "скрыто" in page
        for secret in ("Иванов", "+998 90", "Описание ситуации", "Дополнение заявителя"):
            assert secret not in page, (url, secret)
    assert client.get(reverse("antikor_appeals:delete", args=[appeal.pk])).status_code in (302, 403)

    group.permissions.add(Permission.objects.get(codename="view_personal_data"))
    viewer = django_user_model.objects.get(pk=viewer.pk)  # сбросить кэш прав
    client.force_login(viewer)
    assert "Иванов Иван Иванович" in client.get(reverse("antikor_appeals:inspect", args=[appeal.pk])).content.decode()


def test_admin_search_by_number_and_username(h, django_user_model):
    from django.urls import reverse

    first = h.submit_appeal()
    second = h.submit_appeal(chat_id=CITIZEN_2)
    Appeal.objects.filter(pk=second.pk).update(telegram_username="other_user")
    client = Client()
    client.force_login(django_user_model.objects.create_superuser("admin", "admin@example.com", "x"))
    url = reverse("antikor_appeals:index_results")

    def found(query):
        page = client.get(url, {"q": query}).content.decode()
        return {pk for pk in (first.pk, second.pk) if f"/inspect/{pk}/" in page}

    assert found(f"№{first.pk}") == {first.pk}
    assert found(str(second.pk)) == {second.pk}
    assert found("@other") == {second.pk}
    Appeal.objects.filter(pk=first.pk).update(telegram_username="")
    page = client.get(url).content.decode()
    assert "@other_user" in page and "@имя не задано" in page
    assert "ordering=telegram_username" in page  # сортировка по столбцу осталась
    inspect = client.get(reverse("antikor_appeals:inspect", args=[first.pk])).content.decode()
    assert "@имя не задано" in inspect and str(CITIZEN) in inspect
    filtered = client.get(url, {"status": "closed"}).content.decode()
    assert f"/inspect/{first.pk}/" not in filtered


def test_bot_settings_page_is_for_superusers_only(db, django_user_model):
    from django.urls import reverse

    url = reverse("wagtailsettings:edit", args=["antikor", "telegrambotsettings"])
    editor = django_user_model.objects.create_user("editor", "editor@example.com", "x")
    client = Client()
    client.force_login(editor)
    assert client.get(url).status_code in (302, 403)
    client.force_login(django_user_model.objects.create_superuser("root", "root@example.com", "x"))
    response = client.get(url, follow=True)
    assert response.status_code == 200
    page = response.content.decode()
    assert "Токен бота" in page and "ID группы для обращений" in page and "Telegram ID ответственных" in page
