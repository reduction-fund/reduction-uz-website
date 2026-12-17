from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "Ядро сайта"

    def ready(self) -> None:
        from . import checks  # noqa: F401 — регистрирует системные проверки
        from .languages import register_language_info

        register_language_info()
