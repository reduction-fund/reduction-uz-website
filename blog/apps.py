import os

from django.apps import AppConfig
from django.conf import settings


class BlogConfig(AppConfig):
    name = "blog"
    verbose_name = "Видеоблог"

    def ready(self):
        from . import signals  # noqa: F401

        # Большие видео при загрузке пишутся во временный файл. /tmp в контейнере —
        # в оперативной памяти, поэтому временный каталог — на томе с медиафайлами.
        temp_dir = getattr(settings, "FILE_UPLOAD_TEMP_DIR", None)
        if temp_dir:
            try:
                os.makedirs(temp_dir, exist_ok=True)
            except OSError:
                pass  # контейнер без тома media (бот, планировщик) видео не принимает
