"""Цикл получения обновлений от Telegram (long polling).

Настройки (токен, группа, ответственные, включён ли бот) перечитываются из админки на каждом
шаге, поэтому после их изменения перезапускать бота не нужно.
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings
from django.db import close_old_connections, connection
from django.utils import timezone

from . import texts
from .bot import AppealBot
from .models import TelegramBotSettings
from .telegram import TelegramAPI, TelegramError, TelegramNetworkError

logger = logging.getLogger("antikor")

PENDING_INTERVAL = 30  # секунд между попытками дослать темы, карточки и сообщения после сбоев
ALBUM_POLL_TIMEOUT = 1  # секунд: пока ответ-альбом ждёт остальные части, опрашиваем Telegram чаще
BACKGROUND_WORKERS = 4  # потоки для второстепенных вызовов Telegram (ответ на нажатие, реакции)
COMMAND_LANGUAGES = [(None, "ru"), ("ru", "ru"), ("uz", "uz-latn"), ("en", "en")]


@dataclass(frozen=True)
class BotConfig:
    enabled: bool
    token: str
    group_id: int | None
    reviewer_ids: frozenset


def load_config() -> BotConfig:
    """Переменные окружения (.env) важнее значений из админки."""
    stored = TelegramBotSettings.load()
    group_id = settings.TELEGRAM_GROUP_ID if settings.TELEGRAM_GROUP_ID is not None else stored.group_id
    reviewers = set(settings.TELEGRAM_REVIEWER_IDS or stored.reviewer_id_list)
    if settings.TELEGRAM_OPERATOR_CHAT_ID is not None:  # прежняя переменная окружения
        reviewers.add(settings.TELEGRAM_OPERATOR_CHAT_ID)
    return BotConfig(
        enabled=stored.enabled,
        token=settings.TELEGRAM_BOT_TOKEN or stored.token,
        group_id=group_id,
        reviewer_ids=frozenset(reviewers),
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
        self.bot_id = None
        self.checked_group = 0  # 0 — группа ещё не проверялась (None — группа не задана)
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

        if config.group_id != self.checked_group:
            self.check_group(config)
        bot = AppealBot(self.api, config.group_id, config.reviewer_ids, background=self.background)
        polled_at = timezone.now()
        timeout = min(ALBUM_POLL_TIMEOUT, self.poll_timeout) if bot.waiting_albums().exists() else self.poll_timeout
        try:
            updates = self.api.get_updates(self.offset, timeout=timeout)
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
        try:
            bot.release_albums(polled_at)
        except Exception:
            logger.exception("Ошибка при отправке альбома")
        if time.monotonic() >= self.next_pending_check:
            self.next_pending_check = time.monotonic() + PENDING_INTERVAL
            try:
                bot.process_pending()
            except Exception:
                logger.exception("Ошибка при повторной отправке")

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
        self.bot_id = me.get("id")
        self.checked_group = 0
        self._status = None
        logger.info("Подключён бот @%s.", username)
        return True

    def check_group(self, config: BotConfig) -> None:
        """Проверяет группу обращений и права бота; о проблемах пишет в журнал (без персональных данных)."""
        self.checked_group = config.group_id
        if config.group_id is None:
            logger.warning(
                "Не задана группа для обращений: обращения сохраняются и видны в админке, "
                "темы появятся после настройки группы (см. docs/TELEGRAM_BOT.md)."
            )
            return
        if not config.reviewer_ids:
            logger.warning("Не заданы Telegram ID ответственных: отвечать заявителям из группы некому.")
        try:
            chat = self.api.get_chat(config.group_id)
            member = self.api.get_chat_member(config.group_id, self.bot_id) if self.bot_id else {}
        except (TelegramError, TelegramNetworkError) as exc:
            logger.error("Группа обращений недоступна боту (%s). Добавьте бота в группу администратором.", exc)
            return
        if not chat.get("is_forum"):
            logger.error("В группе обращений не включены темы (Topics): включите их в настройках группы.")
        if member.get("status") not in ("administrator", "creator") or not member.get("can_manage_topics"):
            logger.error("Бот не администратор группы или у него нет права «Управление темами».")
        else:
            logger.info("Группа обращений подключена, ответственных: %s.", len(config.reviewer_ids))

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
