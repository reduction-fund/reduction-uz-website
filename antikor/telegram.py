"""Минимальный клиент Telegram Bot API на стандартной библиотеке Python.

Боту нужно всего несколько методов, поэтому сторонняя библиотека не используется.
Токен не попадает ни в журналы, ни в тексты ошибок.
"""

import json
import time
import urllib.error
import urllib.request

API_BASE = "https://api.telegram.org"


class TelegramError(Exception):
    """Telegram ответил ошибкой (неверный токен, бот заблокирован пользователем и т.п.)."""

    def __init__(self, description: str, error_code: int | None = None, retry_after: int | None = None):
        super().__init__(description)
        self.description = description
        self.error_code = error_code
        self.retry_after = retry_after


class TelegramNetworkError(Exception):
    """Нет связи с Telegram (сеть, DNS, тайм-аут)."""


class TelegramAPI:
    def __init__(self, token: str, base_url: str = API_BASE, timeout: float = 15):
        self._token = token
        self._base = base_url.rstrip("/")
        self.timeout = timeout

    def __repr__(self) -> str:  # токен не выводится
        return "<TelegramAPI>"

    def call(self, method: str, payload: dict | None = None, timeout: float | None = None):
        url = f"{self._base}/bot{self._token}/{method}"
        data = json.dumps(payload or {}).encode()
        # Адрес всегда https://api.telegram.org (или заданный администратором), не от пользователя.
        request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})  # noqa: S310
        for attempt in range(2):
            try:
                with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:  # noqa: S310  # nosec B310
                    body = json.load(response)
            except urllib.error.HTTPError as exc:
                try:
                    body = json.load(exc)
                except ValueError:
                    raise TelegramError(f"HTTP {exc.code}", exc.code) from None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                reason = getattr(exc, "reason", exc)
                raise TelegramNetworkError(str(reason)) from None
            if body.get("ok"):
                return body.get("result")
            retry_after = (body.get("parameters") or {}).get("retry_after")
            if retry_after and retry_after <= 30 and attempt == 0:
                time.sleep(retry_after)
                continue
            raise TelegramError(body.get("description", "unknown error"), body.get("error_code"), retry_after)
        raise TelegramError("too many requests", 429)

    # --- методы, которые использует бот ---

    def get_me(self) -> dict:
        return self.call("getMe")

    def delete_webhook(self) -> None:
        self.call("deleteWebhook", {"drop_pending_updates": False})

    def set_my_commands(self, commands: list[dict], language_code: str | None = None) -> None:
        payload = {"commands": commands}
        if language_code:
            payload["language_code"] = language_code
        self.call("setMyCommands", payload)

    def get_updates(self, offset: int | None = None, timeout: int = 20, limit: int = 50) -> list[dict]:
        payload = {"timeout": timeout, "limit": limit, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            payload["offset"] = offset
        return self.call("getUpdates", payload, timeout=timeout + 10)

    def send_message(
        self, chat_id: int, text: str, reply_markup: dict | None = None, reply_to: int | None = None
    ) -> dict:
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        if reply_to:
            payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        return self.call("sendMessage", payload)

    def copy_message(self, chat_id: int, from_chat_id: int, message_id: int, reply_to: int | None = None) -> dict:
        payload = {"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": message_id}
        if reply_to:
            payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        return self.call("copyMessage", payload)

    def edit_message_text(self, chat_id: int, message_id: int, text: str) -> None:
        self.call("editMessageText", {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"})

    def remove_inline_keyboard(self, chat_id: int, message_id: int) -> None:
        self.call("editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id})

    def answer_callback(self, callback_id: str, text: str | None = None) -> None:
        payload = {"callback_query_id": callback_id}
        if text:
            payload["text"] = text
        self.call("answerCallbackQuery", payload)

    def set_reaction(self, chat_id: int, message_id: int, emoji: str) -> None:
        self.call(
            "setMessageReaction",
            {"chat_id": chat_id, "message_id": message_id, "reaction": [{"type": "emoji", "emoji": emoji}]},
        )
