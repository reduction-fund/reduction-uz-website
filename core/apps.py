from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "Ядро сайта"

    def ready(self) -> None:
        from . import checks, pagecache, published_files  # noqa: F401 — checks регистрирует системные проверки
        from .languages import register_language_info
        from .uploads import prepare_upload_temp_dir

        register_language_info()
        pagecache.connect_signals()
        published_files.connect_signals()
        prepare_upload_temp_dir()
