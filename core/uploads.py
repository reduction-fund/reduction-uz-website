"""Каталог временных файлов загрузки (FILE_UPLOAD_TEMP_DIR).

Файл больше FILE_UPLOAD_MAX_MEMORY_SIZE (по умолчанию 2,5 МБ) Django при загрузке сначала
пишет во временный файл в этом каталоге: так загружаются видео блога и крупные фотографии.
Если каталог недоступен приложению для записи, такая загрузка заканчивается ошибкой 500.

Раньше каталог попадал в Docker-образ с владельцем root (его создавал ``collectstatic`` при
сборке), а оттуда — в том ``media``, где приложение работает от пользователя ``app``.
Каталог при этом пустой, а ``media`` принадлежит ``app``, поэтому приложение при запуске
может удалить его и создать заново уже от своего имени.
"""

import logging
import os

from django.conf import settings

logger = logging.getLogger(__name__)


def writable_dir(path) -> bool:
    return os.path.isdir(path) and os.access(path, os.W_OK | os.X_OK)


def prepare_upload_temp_dir() -> None:
    """Создать каталог временных файлов загрузки; недоступный для записи пустой каталог — пересоздать."""
    path = getattr(settings, "FILE_UPLOAD_TEMP_DIR", None)
    if not path:
        return
    if os.path.isdir(path) and not writable_dir(path):
        try:
            os.rmdir(path)
            logger.warning("Каталог временных файлов загрузки %s был недоступен для записи и пересоздан", path)
        except OSError:
            pass  # не пустой или нет прав на media: об этом сообщит manage.py check --deploy (core.W002)
    try:
        # Права задаются явно: команды через `docker compose exec` выполняются с umask 0.
        os.makedirs(path, mode=0o700, exist_ok=True)
    except OSError:
        pass  # контейнер без тома media или файловая система только для чтения: загрузки здесь не принимаются
