from django.apps import AppConfig


class BlogConfig(AppConfig):
    name = "blog"
    verbose_name = "Видеоблог"

    def ready(self):
        # Каталог временных файлов для загрузки больших видео готовит core (core/uploads.py).
        from . import signals  # noqa: F401
