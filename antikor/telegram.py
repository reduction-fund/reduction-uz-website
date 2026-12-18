"""Минимальный клиент Telegram Bot API на стандартной библиотеке Python.

Боту нужно всего несколько методов, поэтому сторонняя библиотека не используется.
Токен не попадает ни в журналы, ни в тексты ошибок.

Скорость: соединение с Telegram держится открытым (keep-alive) и используется повторно.
Без этого каждый вызов заново проходит DNS, TCP и TLS — из Узбекистана это 0,5–1 с
на каждое сообщение бота. Соединения отдельные для каждого потока: фоновые вызовы
(снять кнопки, ответить на нажатие) не ждут основной цикл и не мешают ему.
"""

import base64
import http.client
import json
import ssl
import threading
import time
import urllib.request
from urllib.parse import unquote, urlsplit

API_BASE = "https://api.telegram.org"
# Сбои соединения, после которых запрос безопасно повторить на новом соединении:
# сервер закрыл простаивавшее соединение до того, как принял запрос.
STALE_CONNECTION_ERRORS = (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError)


class TelegramError(Exception):
    """Telegram ответил ошибкой (неверный токен, бот заблокирован пользователем и т.п.)."""

    def __init__(self, description: str, error_code: int | None = None, retry_after: int | None = None):
        super().__init__(description)
        self.description = description
        self.error_code = error_code
        self.retry_after = retry_after


class TelegramNetworkError(Exception):
    """Нет связи с Telegram (сеть, DNS, тайм-аут)."""


def _proxy_for(scheme: str, host: str) -> str | None:
    """Прокси из окружения (HTTPS_PROXY, NO_PROXY) — как у urllib; на сервере обычно не задан."""
    proxy = urllib.request.getproxies().get(scheme)
    if not proxy or urllib.request.proxy_bypass(host):
        return None
    return proxy


class TelegramAPI:
    def __init__(self, token: str, base_url: str = API_BASE, timeout: float = 15):
        self._token = token
        parts = urlsplit(base_url.rstrip("/"))
        self._scheme = parts.scheme or "https"
        self._host = parts.hostname or "api.telegram.org"
        self._port = parts.port
        self._prefix = parts.path
        self.timeout = timeout
        self._local = threading.local()
        self._open = set()  # соединения всех потоков — чтобы закрыть их при остановке
        self._lock = threading.Lock()
        self._ssl_context = ssl.create_default_context() if self._scheme == "https" else None

    def __repr__(self) -> str:  # токен не выводится
        return "<TelegramAPI>"

    # ------------------------------------------------------------ соединение

    def _new_connection(self, timeout: float):
        default_port = 443 if self._scheme == "https" else 80
        proxy = _proxy_for(self._scheme, self._host)
        if proxy:
            # Через прокси: CONNECT к Telegram, затем TLS поверх туннеля.
            parts = urlsplit(proxy)
            headers = {}
            if parts.username:
                credentials = f"{unquote(parts.username)}:{unquote(parts.password or '')}".encode()
                headers["Proxy-Authorization"] = "Basic " + base64.b64encode(credentials).decode()
            if self._scheme == "https":
                conn = http.client.HTTPSConnection(
                    parts.hostname, parts.port or 80, timeout=timeout, context=self._ssl_context
                )
            else:
                conn = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)
            conn.set_tunnel(self._host, self._port or default_port, headers=headers)
            return conn
        if self._scheme == "https":
            return http.client.HTTPSConnection(self._host, self._port, timeout=timeout, context=self._ssl_context)
        return http.client.HTTPConnection(self._host, self._port, timeout=timeout)

    def _connection(self, timeout: float):
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._local.conn = self._new_connection(timeout)
            with self._lock:
                self._open.add(conn)
        conn.timeout = timeout
        if conn.sock is not None:
            conn.sock.settimeout(timeout)
        return conn

    def _drop_connection(self) -> None:
        conn = getattr(self._local, "conn", None)
        self._local.conn = None
        if conn is not None:
            with self._lock:
                self._open.discard(conn)
            conn.close()

    def close(self) -> None:
        """Закрывает соединения всех потоков."""
        self._local.conn = None
        with self._lock:
            connections, self._open = self._open, set()
        for conn in connections:
            conn.close()

    def _request(self, method: str, data: bytes, timeout: float) -> tuple[int, bytes]:
        path = f"{self._prefix}/bot{self._token}/{method}"
        headers = {"Content-Type": "application/json", "Connection": "keep-alive"}
        for attempt in range(2):
            conn = self._connection(timeout)
            reused = conn.sock is not None
            try:
                conn.request("POST", path, body=data, headers=headers)
                response = conn.getresponse()
                body = response.read()
            except STALE_CONNECTION_ERRORS:
                self._drop_connection()
                if reused and attempt == 0:
                    continue  # простаивавшее соединение закрыто сервером — повторяем на новом
                raise
            except Exception:
                self._drop_connection()
                raise
            if response.will_close:
                self._drop_connection()
            return response.status, body
        raise TelegramNetworkError("connection closed")  # pragma: no cover

    # ------------------------------------------------------------ вызов метода

    def call(self, method: str, payload: dict | None = None, timeout: float | None = None):
        data = json.dumps(payload or {}).encode()
        for attempt in range(2):
            try:
                status, raw = self._request(method, data, timeout or self.timeout)
            except (OSError, http.client.HTTPException) as exc:
                # Текст ошибки не содержит токена: адрес запроса в исключения не попадает.
                raise TelegramNetworkError(exc.__class__.__name__ + (f": {exc}" if str(exc) else "")) from None
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                raise TelegramError(f"HTTP {status}", status) from None
            if body.get("ok"):
                return body.get("result")
            retry_after = (body.get("parameters") or {}).get("retry_after")
            if retry_after and retry_after <= 30 and attempt == 0:
                time.sleep(retry_after)
                continue
            raise TelegramError(body.get("description", "unknown error"), body.get("error_code") or status, retry_after)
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
        self,
        chat_id: int,
        text: str,
        reply_markup: dict | None = None,
        reply_to: int | None = None,
        thread_id: int | None = None,
    ) -> dict:
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        if thread_id:
            payload["message_thread_id"] = thread_id
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        if reply_to:
            payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        return self.call("sendMessage", payload)

    def copy_message(
        self,
        chat_id: int,
        from_chat_id: int,
        message_id: int,
        reply_to: int | None = None,
        thread_id: int | None = None,
        caption: str | None = None,
    ) -> dict:
        """Копия сообщения без пометки «переслано»; caption (HTML) заменяет подпись медиафайла."""
        payload = {"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": message_id}
        if thread_id:
            payload["message_thread_id"] = thread_id
        if caption is not None:
            payload["caption"] = caption
            payload["parse_mode"] = "HTML"
        if reply_to:
            payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        return self.call("copyMessage", payload)

    def edit_message_text(self, chat_id: int, message_id: int, text: str, reply_markup: dict | None = None) -> None:
        payload = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        self.call("editMessageText", payload)

    def edit_reply_markup(self, chat_id: int, message_id: int, reply_markup: dict | None) -> None:
        payload = {"chat_id": chat_id, "message_id": message_id}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        self.call("editMessageReplyMarkup", payload)

    def remove_inline_keyboard(self, chat_id: int, message_id: int) -> None:
        self.edit_reply_markup(chat_id, message_id, None)

    def answer_callback(self, callback_id: str, text: str | None = None, show_alert: bool = False) -> None:
        payload = {"callback_query_id": callback_id}
        if text:
            payload["text"] = text
        if show_alert:
            payload["show_alert"] = True
        self.call("answerCallbackQuery", payload)

    def set_reaction(self, chat_id: int, message_id: int, emoji: str) -> None:
        self.call(
            "setMessageReaction",
            {"chat_id": chat_id, "message_id": message_id, "reaction": [{"type": "emoji", "emoji": emoji}]},
        )

    # --- темы (Topics) в группе ответственных ---

    def create_forum_topic(self, chat_id: int, name: str, icon_color: int | None = None) -> dict:
        payload = {"chat_id": chat_id, "name": name[:128]}
        if icon_color is not None:
            payload["icon_color"] = icon_color
        return self.call("createForumTopic", payload)

    def edit_forum_topic(self, chat_id: int, thread_id: int, name: str) -> None:
        self.call("editForumTopic", {"chat_id": chat_id, "message_thread_id": thread_id, "name": name[:128]})

    def close_forum_topic(self, chat_id: int, thread_id: int) -> None:
        self.call("closeForumTopic", {"chat_id": chat_id, "message_thread_id": thread_id})

    def reopen_forum_topic(self, chat_id: int, thread_id: int) -> None:
        self.call("reopenForumTopic", {"chat_id": chat_id, "message_thread_id": thread_id})

    def pin_message(self, chat_id: int, message_id: int) -> None:
        self.call("pinChatMessage", {"chat_id": chat_id, "message_id": message_id, "disable_notification": True})

    def get_chat(self, chat_id: int) -> dict:
        return self.call("getChat", {"chat_id": chat_id})

    def get_chat_member(self, chat_id: int, user_id: int) -> dict:
        return self.call("getChatMember", {"chat_id": chat_id, "user_id": user_id})
