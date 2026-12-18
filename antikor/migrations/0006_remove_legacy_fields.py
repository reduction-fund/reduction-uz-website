"""Удаление полей прежней схемы (личный чат сотрудника): данные перенесены миграцией 0005."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("antikor", "0005_forum_topics_data")]

    operations = [
        # Значение по умолчанию нужно только для отката миграции (поле возвращается в непустую таблицу).
        migrations.AlterField(
            model_name="appealmessage",
            name="direction",
            field=models.CharField(
                choices=[("in", "От заявителя"), ("out", "Ответ сотрудника")],
                default="in",
                max_length=3,
                verbose_name="Направление",
            ),
        ),
        migrations.RemoveField(
            model_name="appeal",
            name="operator_card_message_id",
        ),
        migrations.RemoveField(
            model_name="appealmessage",
            name="direction",
        ),
        migrations.RemoveField(
            model_name="telegrambotsettings",
            name="operator_chat_id",
        ),
    ]
