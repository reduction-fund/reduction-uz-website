"""Цикл получения обновлений от Telegram (long polling).

Настройки (токен, ID сотрудника, включён ли бот) перечитываются из админки на каждом шаге,
поэтому после их изменения перезапускать бота не нужно.
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings
from django.db import close_old_connections, connection

from . import texts
from .bot import AppealBot
from .models import TelegramBotSettings
from .telegram import TelegramAPI, TelegramError, TelegramNetworkError

logger = logging.getLogger("antikor")

PENDING_CARDS_INTERVAL = 60  # секунд между попытками дослать недоставленные карточки
BACKGROUND_WORKERS = 4  # потоки для второстепенных вызовов Telegram (ответ на нажатие, реакции)
COMMAND_LANGUAGES = [(None, "ru"), ("ru", "ru"), ("uz", "uz-latn"), ("en", "en")]


@dataclass(frozen=True)
class BotConfig:
    enabled: bool
    token: str
    operator_chat_id: int | None


def load_config() -> BotConfig:
    stored = TelegramBotSettings.load()
    operator = settings.TELEGRAM_OPERATOR_CHAT_ID
    return BotConfig(
        enabled=stored.enabled,
        token=settings.TELEGRAM_BOT_TOKEN or stored.token,
        operator_chat_id=operator if operator is not None else stored.operator_chat_id,
    )


class BotRunner:
    def __init__(self, api_factory=None, poll_timeout: int = 15, idle_wait: float = 30, stop_event=None):
        self.api_factory = api_factory or (lambda token: TelegramAPI(token, base_url=settings.TELEGRAM_API_BASE))
        self.poll_timeout = poll_timeout
        self.idle_wait = idle_wait
        self.stop_event = stop_event or threading.Event()
        self.api = None
        self.token = None
        self.offset = None
        self.failures = 0
        self.next_pending_check = 0.0
        self._status = None
        self.executor = ThreadPoolExecutor(max_workers=BACKGROUND_WORKERS, thread_name_prefix="telegram")

    def background(self, func, *args) -> None:
        def task():
            try:
                func(*args)
            except Exception:
                logger.exception("Ошибка фонового вызова Telegram")

        self.executor.submit(task)

    # ------------------------------------------------------------------

    def stop(self) -> None:
        self.stop_event.set()

    def wait(self, seconds: float) -> None:
        self.stop_event.wait(seconds)

    def backoff(self) -> None:
        self.failures += 1
        self.wait(min(60, 2**self.failures))

    def report(self, status: str, message: str, level: int = logging.INFO) -> None:
        """Пишет в журнал о смене состояния (без повторов каждые несколько секунд)."""
        if status != self._status:
            self._status = status
            logger.log(level, message)

    # ------------------------------------------------------------------

    def run(self, max_steps: int | None = None) -> None:
        steps = 0
        while not self.stop_event.is_set():
            self.step()
            steps += 1
            if max_steps is not None and steps >= max_steps:
                break
        self.shutdown()

    def step(self) -> None:
        # Бот работает долго: как Django между запросами, закрываем устаревшие и сломанные
        # соединения с базой. Внутри транзакции (в тестах) соединение закрывать нельзя.
        if not connection.in_atomic_block:
            close_old_connections()
        try:
            config = load_config()
        except Exception:
            logger.exception("Не удалось прочитать настройки бота (база данных недоступна?)")
            self.backoff()
            return

        if not config.token:
            self.report(
                "no-token",
                "Токен бота не задан: укажите его в админке, «Настройки» → «Telegram-бот (антикоррупция)».",
            )
            self.token = self.api = None
            self.wait(self.idle_wait)
            return
        if not config.enabled:
            self.report("disabled", "Бот выключен в настройках, обращения не принимаются.")
            self.token = self.api = None
            self.wait(self.idle_wait)
            return
        if config.token != self.token and not self.connect(config):
            return

        bot = AppealBot(self.api, config.operator_chat_id, background=self.background)
        try:
            updates = self.api.get_updates(self.offset, timeout=self.poll_timeout)
        except TelegramError as exc:
            if exc.error_code == 401:
                self.report("unauthorized", "Telegram отклонил токен. Проверьте его в админке.", logging.ERROR)
                self.token = self.api = None
                self.wait(60)
            elif exc.error_code == 409:
                self.report(
                    "conflict",
                    "Этот токен уже используется другой копией бота (например, на сервере и в VS Code одновременно). "
                    "Для проверки на компьютере создайте отдельного тестового бота.",
                    logging.ERROR,
                )
                self.wait(15)
            else:
                logger.warning("Ошибка Telegram: %s", exc)
                self.backoff()
            return
        except TelegramNetworkError as exc:
            self.report("network", f"Нет связи с Telegram ({exc}), повторяю попытки…", logging.WARNING)
            self.backoff()
            return

        self.failures = 0
        self.report("running", "Бот работает и принимает обращения.")
        for update in updates:
            self.offset = update["update_id"] + 1
            try:
                bot.handle_update(update)
            except Exception:
                # Не записываем содержимое: в нём персональные данные.
                logger.exception("Ошибка при обработке обновления %s", update.get("update_id"))
        if time.monotonic() >= self.next_pending_check:
            self.next_pending_check = time.monotonic() + PENDING_CARDS_INTERVAL
            bot.deliver_pending_cards()

    def connect(self, config: BotConfig) -> bool:
        self.close_api()
        api = self.api_factory(config.token)
        try:
            me = api.get_me()
            api.delete_webhook()  # long polling не работает, если у бота установлен вебхук
        except TelegramError as exc:
            self.report("unauthorized", f"Telegram не принял токен ({exc}). Проверьте его в админке.", logging.ERROR)
            self.wait(60)
            return False
        except TelegramNetworkError as exc:
            self.report("network", f"Нет связи с Telegram ({exc}), повторяю попытки…", logging.WARNING)
            self.backoff()
            return False

        for language_code, lang in COMMAND_LANGUAGES:
            try:
                api.set_my_commands(
                    [{"command": "start", "description": texts.t(lang, "command_start")}], language_code=language_code
                )
            except (TelegramError, TelegramNetworkError) as exc:
                logger.info("Не удалось задать меню команд: %s", exc)
                break

        username = me.get("username", "")
        TelegramBotSettings.objects.exclude(bot_username=username).update(bot_username=username)
        self.api, self.token, self.offset, self.failures = api, config.token, None, 0
        self._status = None
        logger.info("Подключён бот @%s.", username)
        if not config.operator_chat_id:
            logger.warning(
                "Не задан Telegram ID ответственного сотрудника: обращения будут видны только в админке. "
                "Узнать ID: отправьте боту /id."
            )
        return True

    def close_api(self) -> None:
        close = getattr(self.api, "close", None)
        if close is not None:
            close()

    def shutdown(self) -> None:
        """Дожидается фоновых вызовов и подтверждает Telegram обработанные обновления."""
        self.executor.shutdown(wait=True)
        if self.api is not None and self.offset is not None:
            try:
                self.api.get_updates(self.offset, timeout=0)
            except (TelegramError, TelegramNetworkError):
                pass
        self.close_api()
