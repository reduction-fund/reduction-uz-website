"""Тесты антикоррупционного Telegram-бота на поддельном Telegram API (без сети)."""

import re
import string

import pytest
from django.test import Client, override_settings

from antikor import texts
from antikor.bot import TEXT_LIMIT, AppealBot, normalize_phone
from antikor.models import Appeal, AppealMessage, Chat, MessageLink, TelegramBotSettings
from antikor.telegram import TelegramError, TelegramNetworkError

OPERATOR = 1000
CITIZEN = 2000
CITIZEN_2 = 3000


class FakeAPI:
    """Запоминает вызовы и выдаёт номера сообщений, как настоящий Telegram."""

    def __init__(self):
        self.calls = []
        self.next_id = 500
        self.fail = {}  # chat_id → исключение при отправке в этот чат
        self.lose_reply = set()  # chat_id: сообщение доставлено, но ответ Telegram потерялся
        self.updates = []
        self.updates_error = None

    def _new_id(self):
        self.next_id += 1
        return self.next_id

    def _check(self, chat_id):
        if chat_id in self.fail:
            raise self.fail[chat_id]

    def send_message(self, chat_id, text, reply_markup=None, reply_to=None):
        self._check(chat_id)
        message_id = self._new_id()
        self.calls.append(("send", chat_id, text, reply_markup, reply_to, message_id))
        if chat_id in self.lose_reply:
            raise TelegramNetworkError("TimeoutError: The read operation timed out")
        return {"message_id": message_id}

    def copy_message(self, chat_id, from_chat_id, message_id, reply_to=None):
        self._check(chat_id)
        new_id = self._new_id()
        self.calls.append(("copy", chat_id, from_chat_id, message_id, reply_to, new_id))
        return {"message_id": new_id}

    def edit_message_text(self, chat_id, message_id, text):
        self.calls.append(("edit", chat_id, message_id, text))

    def remove_inline_keyboard(self, chat_id, message_id):
        self.calls.append(("unkeyboard", chat_id, message_id))

    def answer_callback(self, callback_id, text=None):
        self.calls.append(("answer", callback_id, text))

    def set_reaction(self, chat_id, message_id, emoji):
        self._check(chat_id)
        self.calls.append(("react", chat_id, message_id, emoji))

    # для BotRunner
    def get_me(self):
        return {"username": "example_test_bot"}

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

    def last_text(self, chat_id):
        return self.sent(chat_id)[-1][2]

    def last_markup(self, chat_id):
        return self.sent(chat_id)[-1][3]


class Harness:
    def __init__(self, operator=OPERATOR):
        self.api = FakeAPI()
        self.bot = AppealBot(self.api, operator)
        self.msg_id = 0
        self.update_id = 0
        self.callback_id = 0

    def message(self, chat_id, text=None, reply_to=None, chat_type="private", username="citizen", **extra):
        self.msg_id += 1
        message = {
            "message_id": self.msg_id,
            "chat": {"id": chat_id, "type": chat_type},
            "from": {"id": chat_id, "first_name": "Тест", "username": username},
            **extra,
        }
        if text is not None:
            message["text"] = text
        if reply_to is not None:
            message["reply_to_message"] = {"message_id": reply_to}
        self.update_id += 1
        self.bot.handle_update({"update_id": self.update_id, "message": message})
        return self.msg_id

    def press(self, chat_id, data, message_id):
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
                    "from": {"id": chat_id, "username": "citizen"},
                    "message": {"message_id": message_id, "chat": {"id": chat_id, "type": "private"}},
                },
            }
        )

    def button_data(self, message_id, prefix):
        for call in self.api.calls:
            if call[0] == "send" and call[5] == message_id and call[3] and "inline_keyboard" in call[3]:
                for row in call[3]["inline_keyboard"]:
                    for button in row:
                        if button["callback_data"].startswith(f"{prefix}:"):
                            return button["callback_data"]
        return prefix

    def draft_message(self, chat_id, key):
        return Chat.objects.get(chat_id=chat_id).draft[key]

    def submit_appeal(self, chat_id=CITIZEN, lang="ru", text="Описание ситуации для проверки работы бота."):
        self.message(chat_id, "/start")
        self.press(chat_id, f"lang:{lang}", self.draft_message(chat_id, "lang_msg"))
        self.message(chat_id, "Иванов Иван Иванович")
        self.message(chat_id, "90 123 45 67")
        self.press(chat_id, "region:samarkand", self.draft_message(chat_id, "region_msg"))
        self.message(chat_id, text)
        self.press(chat_id, "confirm:yes", self.draft_message(chat_id, "summary_msg"))
        return Appeal.objects.filter(chat__chat_id=chat_id).latest("pk")


@pytest.fixture
def h(db):
    return Harness()


# ---------------------------------------------------------------- заполнение обращения


def test_full_flow_creates_appeal_and_notifies_operator(h):
    h.message(CITIZEN, "/start")
    markup = h.api.last_markup(CITIZEN)
    labels = [row[0]["text"] for row in markup["inline_keyboard"]]
    assert labels == [label for _code, label in texts.LANGUAGES]  # 4 языка, по одной кнопке в ряд

    h.press(CITIZEN, "lang:ru", h.draft_message(CITIZEN, "lang_msg"))
    greeting = h.api.last_text(CITIZEN)
    assert "Все ваши данные конфиденциальны и не передаются третьим лицам" in greeting
    assert "Без указания точных данных мы не сможем найти вас и оказать помощь" in greeting
    assert "Шаг 1 из 4" in greeting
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
    assert "Шаг 4 из 4" in h.api.last_text(CITIZEN)

    h.message(CITIZEN, "Сотрудник требует деньги за включение в список.")
    summary = h.api.last_text(CITIZEN)
    for part in ("Иванов Иван Иванович", "+998 90 123 45 67", "Республика Каракалпакстан", "требует"):
        assert part in summary
    assert "@citizen" not in summary
    buttons = [row[0]["text"] for row in h.api.last_markup(CITIZEN)["inline_keyboard"]]
    assert buttons == ["✅ Подтвердить и отправить", "✏️ Отменить и заполнить заново"]

    h.press(CITIZEN, "confirm:yes", h.draft_message(CITIZEN, "summary_msg"))
    appeal = Appeal.objects.get()
    assert (appeal.full_name, appeal.phone, appeal.region) == (
        "Иванов Иван Иванович",
        "+998 90 123 45 67",
        "karakalpakstan",
    )
    assert appeal.telegram_username == "citizen" and appeal.telegram_user_id == CITIZEN
    assert appeal.language == "ru"

    card = h.api.sent(OPERATOR)[-1]
    assert f"Обращение №{appeal.pk}" in card[2] and "Иванов Иван Иванович" in card[2]
    assert appeal.operator_card_message_id == card[5]
    assert MessageLink.objects.filter(chat_id=OPERATOR, message_id=card[5], appeal=appeal).exists()

    done = h.api.last_text(CITIZEN)
    assert done.startswith(f"✅ Ваша заявка №{appeal.pk} принята и обрабатывается.")
    assert h.api.last_markup(CITIZEN)["keyboard"][0][0]["text"] == "📝 Новое обращение"
    assert Chat.objects.get(chat_id=CITIZEN).state == "sent"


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
    h.message(CITIZEN, "Description of the situation.")
    h.press(CITIZEN, "confirm:no", h.draft_message(CITIZEN, "summary_msg"))
    chat = Chat.objects.get(chat_id=CITIZEN)
    assert (chat.state, chat.language, chat.draft) == ("name", "en", {})
    assert texts.t("en", "ask_name") in h.api.last_text(CITIZEN)
    assert h.api.last_text(CITIZEN).startswith(texts.t("en", "restarted"))
    assert not Appeal.objects.exists()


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
    h.message(CITIZEN, "Описание ситуации для проверки работы бота.")
    summary_msg = h.api.sent(CITIZEN)[-1][5]
    assert h.draft_message(CITIZEN, "summary_msg") is None
    h.press(CITIZEN, "confirm:yes", summary_msg)
    appeal = Appeal.objects.get()
    assert (appeal.region, appeal.full_name) == ("jizzakh", "Иванов Иван")
    assert h.api.sent(OPERATOR), "карточка ушла сотруднику"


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
    bot = AppealBot(api, OPERATOR, background=lambda fn, *args: queued.append((fn, args)))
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
    assert "Шаг 1 из 4" in api.last_text(CITIZEN) or "1/4" in api.last_text(CITIZEN)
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
    card = h.api.sent(OPERATOR)[-1][2]
    assert "&lt;script&gt;" in card and "<script>" not in card
    assert appeal.text.startswith("<b>")  # в базе хранится как есть


# ---------------------------------------------------------------- переписка


def test_followups_in_several_messages_go_to_operator(h):
    appeal = h.submit_appeal()
    card_id = appeal.operator_card_message_id
    first = h.message(CITIZEN, "Это было 5 декабря,")
    h.message(CITIZEN, "в районном отделе.")
    h.message(CITIZEN, None, photo=[{"file_id": "x"}], caption="Фото квитанции")

    to_operator = [c for c in h.api.calls if c[0] in ("send", "copy") and c[1] == OPERATOR][1:]
    assert len(to_operator) == 3
    assert all(c[4] == card_id for c in to_operator)  # все — ответом на карточку обращения
    assert "Дополнение к обращению" in to_operator[0][2] and "5 декабря" in to_operator[0][2]
    assert to_operator[2][0] == "copy"  # фото пересылается копией
    assert ("react", CITIZEN, first, "👍") in h.api.calls
    assert list(appeal.messages.values_list("kind", flat=True)) == ["text", "text", "photo"]


def test_operator_reply_reaches_citizen_and_citizen_answer_returns(h):
    appeal = h.submit_appeal()
    h.message(OPERATOR, "Уточните, пожалуйста, дату и место.", reply_to=appeal.operator_card_message_id)
    answer = h.api.sent(CITIZEN)[-1]
    assert answer[2].startswith(f"💬 Ответ по обращению №{appeal.pk}:")
    assert "Уточните, пожалуйста, дату и место." in answer[2]
    assert h.api.last_text(OPERATOR) == f"✅ Отправлено заявителю (обращение №{appeal.pk})."

    # Заявитель отвечает (Reply) на вопрос сотрудника — ответ приходит сотруднику к тому же обращению
    h.message(CITIZEN, "15 ноября, в 10 утра.", reply_to=answer[5])
    assert "15 ноября" in h.api.last_text(OPERATOR)
    directions = list(appeal.messages.values_list("direction", flat=True))
    assert directions == [AppealMessage.Direction.TO_CITIZEN, AppealMessage.Direction.FROM_CITIZEN]

    # Сотрудник может ответить на дополнение (а не только на карточку)
    followup_id = h.api.sent(OPERATOR)[-1][5]
    h.message(OPERATOR, None, reply_to=followup_id, document={"file_id": "doc"})
    copies = [c for c in h.api.calls if c[0] == "copy" and c[1] == CITIZEN]
    assert copies, "документ сотрудника должен быть переслан заявителю"


def test_citizen_reply_goes_to_the_appeal_it_answers(h):
    first = h.submit_appeal(text="Первое обращение: описание ситуации.")
    h.message(OPERATOR, "Вопрос по первому обращению", reply_to=first.operator_card_message_id)
    question_id = h.api.sent(CITIZEN)[-1][5]
    second = h.submit_appeal(text="Второе обращение: описание ситуации.")
    assert Chat.objects.get(chat_id=CITIZEN).active_appeal == second
    h.message(CITIZEN, "Ответ на вопрос по первому", reply_to=question_id)
    assert first.messages.filter(text="Ответ на вопрос по первому").exists()
    assert not second.messages.exists()


def test_operator_is_told_when_citizen_blocked_the_bot(h):
    appeal = h.submit_appeal()
    h.api.fail[CITIZEN] = TelegramError("Forbidden: bot was blocked by the user", 403)
    h.message(OPERATOR, "Ответ", reply_to=appeal.operator_card_message_id)
    assert "заблокировал бота" in h.api.last_text(OPERATOR)
    assert not appeal.messages.exists()


def test_operator_message_without_reply_gets_a_hint(h):
    h.message(OPERATOR, "Ответ без Reply")
    assert h.api.last_text(OPERATOR) == texts.OPERATOR["how_to_reply"]


def test_operator_can_test_the_bot_from_own_account(h):
    appeal = h.submit_appeal(chat_id=OPERATOR)
    assert appeal.chat.chat_id == OPERATOR
    h.message(OPERATOR, "Ответ самому себе", reply_to=appeal.operator_card_message_id)
    assert any("Ответ самому себе" in c[2] for c in h.api.sent(OPERATOR))


def test_appeal_is_kept_when_operator_unreachable_and_delivered_later(db):
    h = Harness(operator=None)
    appeal = h.submit_appeal()
    assert appeal.operator_card_message_id is None
    assert h.api.last_text(CITIZEN) == texts.t("ru", "sent", number=appeal.pk)  # заявитель получает подтверждение

    h.bot.operator_chat_id = OPERATOR
    h.api.fail[OPERATOR] = TelegramNetworkError("timeout")
    h.bot.deliver_pending_cards()
    appeal.refresh_from_db()
    assert appeal.operator_card_message_id is None
    del h.api.fail[OPERATOR]
    h.bot.deliver_pending_cards()
    appeal.refresh_from_db()
    assert appeal.operator_card_message_id is not None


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


def test_button_labels_fit_on_a_phone_screen():
    """Кнопки во всю ширину — до 32 символов (с эмодзи), кнопки регионов (по две в ряд) — до 17."""
    for lang in texts.LANGUAGE_CODES:
        for key in ("confirm_yes", "confirm_no", "new_appeal", "share_phone"):
            assert len(texts.t(lang, key)) <= 32, (lang, key)
        for code in texts.REGION_CODES:
            assert len(texts.region_button(code, lang)) <= 17, (lang, code)
    assert all(len(label) <= 26 for _code, label in texts.LANGUAGES)


def test_longest_card_fits_telegram_limit(h):
    appeal = h.submit_appeal(text="ж" * TEXT_LIMIT)
    Appeal.objects.filter(pk=appeal.pk).update(full_name="Ф" * 150)
    appeal.refresh_from_db()
    h.bot.send_card(appeal)
    card = h.api.sent(OPERATOR)[-1][2]
    visible = re.sub(r"<[^>]+>", "", card)
    assert len(visible) < 4096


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

    form = _settings_form({"enabled": "on", "token": VALID_TOKEN, "operator_chat_id": "1000"}, user)
    assert form.is_valid(), form.errors
    form.save()
    stored = TelegramBotSettings.load()
    assert (stored.token, stored.bot_username, stored.operator_chat_id) == (VALID_TOKEN, "checked_bot", 1000)
    assert VALID_TOKEN not in form.as_div()  # токен не выводится обратно в форму

    form = _settings_form({"enabled": "on", "token": "", "operator_chat_id": "1000"}, user)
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


def test_runner_processes_updates_and_uses_admin_settings(db):
    from antikor.runner import BotRunner

    stored = TelegramBotSettings.load()
    stored.token, stored.operator_chat_id = VALID_TOKEN, OPERATOR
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


@override_settings(TELEGRAM_BOT_TOKEN="999:" + "z" * 35, TELEGRAM_OPERATOR_CHAT_ID=4242)
def test_environment_overrides_admin_settings(db):
    from antikor.runner import load_config

    stored = TelegramBotSettings.load()
    stored.token, stored.operator_chat_id = VALID_TOKEN, OPERATOR
    stored.save()
    config = load_config()
    assert (config.token, config.operator_chat_id) == ("999:" + "z" * 35, 4242)


# ---------------------------------------------------------------- админка


def test_appeals_are_read_only_in_admin(h, django_user_model):
    from django.contrib.auth.models import Group, Permission
    from django.urls import reverse

    appeal = h.submit_appeal()
    admin = django_user_model.objects.create_superuser("admin", "admin@example.com", "x")
    client = Client()
    client.force_login(admin)
    assert client.get(reverse("antikor_appeals:index")).status_code == 200
    inspect = client.get(reverse("antikor_appeals:inspect", args=[appeal.pk]))
    assert inspect.status_code == 200 and "Иванов Иван Иванович" in inspect.content.decode()
    assert client.get(reverse("antikor_appeals:add")).status_code in (302, 403)
    assert client.get(reverse("antikor_appeals:edit", args=[appeal.pk])).status_code in (302, 403)

    viewer = django_user_model.objects.create_user("viewer", "viewer@example.com", "x")
    group = Group.objects.create(name="Антикоррупция-тест")
    group.permissions.add(
        Permission.objects.get(codename="access_admin"), Permission.objects.get(codename="view_appeal")
    )
    viewer.groups.add(group)
    client.force_login(viewer)
    assert client.get(reverse("antikor_appeals:inspect", args=[appeal.pk])).status_code == 200
    assert client.get(reverse("antikor_appeals:delete", args=[appeal.pk])).status_code in (302, 403)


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
    assert "Токен бота" in response.content.decode()
