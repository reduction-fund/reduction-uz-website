"""Ссылка на антикоррупционного бота Фонда видна на сайте ещё до ввода токена.

Имя заполняется, только если оно пустое; после проверки токена его подставит сам бот.
"""

from django.db import migrations

BOT_USERNAME = "Jamgarma_antikor_bot"


def fill(apps, schema_editor):
    TelegramBotSettings = apps.get_model("antikor", "TelegramBotSettings")
    settings = TelegramBotSettings.objects.first() or TelegramBotSettings()
    if not settings.bot_username:
        settings.bot_username = BOT_USERNAME
        settings.save()


class Migration(migrations.Migration):
    dependencies = [("antikor", "0002_bot_username_editable")]

    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
