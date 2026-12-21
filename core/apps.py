from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "Ядро сайта"

    def ready(self) -> None:
        from . import checks  # noqa: F401 — регистрирует системные проверки
        from .languages import register_language_info
        from .pagecache import connect_signals
        from .uploads import prepare_upload_temp_dir

        register_language_info()
        connect_signals()
        prepare_upload_temp_dir()
