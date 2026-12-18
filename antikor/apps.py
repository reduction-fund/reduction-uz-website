from django.apps import AppConfig


class AntikorConfig(AppConfig):
    name = "antikor"
    verbose_name = "Антикоррупционный Telegram-бот"

    def ready(self):
        from . import checks  # noqa: F401 — регистрация проверок
