"""Перенос данных на новую схему.

1. Направление сообщений (in/out) → отправитель (заявитель/ответственный).
2. Telegram ID прежнего ответственного сотрудника → список ответственных.
3. Шифрование уже сохранённых Ф. И. О., телефонов, текстов и черновиков ключом
   ANTIKOR_ENCRYPTION_KEY (без ключа миграция не запустится: см. antikor.E001).

Обратная миграция возвращает данные в открытый вид — только для отката на прежнюю версию.
"""

from django.db import migrations

ENCRYPTED_FIELDS = {
    "Appeal": ["full_name", "phone", "text"],
    "AppealMessage": ["text"],
    "Chat": ["draft"],
}
BATCH = 500


def forwards(apps, schema_editor):
    AppealMessage = apps.get_model("antikor", "AppealMessage")
    AppealMessage.objects.filter(direction="out").update(sender_type="reviewer")
    AppealMessage.objects.filter(direction="in").update(sender_type="applicant")

    Settings = apps.get_model("antikor", "TelegramBotSettings")
    for item in Settings.objects.exclude(operator_chat_id=None):
        if not item.reviewer_ids:
            item.reviewer_ids = str(item.operator_chat_id)
            item.save(update_fields=["reviewer_ids"])

    # Чтение понимает и открытый текст, запись — шифрует.
    for model_name, fields in ENCRYPTED_FIELDS.items():
        model = apps.get_model("antikor", model_name)
        for obj in model.objects.order_by("pk").iterator(chunk_size=BATCH):
            obj.save(update_fields=fields)


def backwards(apps, schema_editor):
    import json

    from antikor import crypto

    connection = schema_editor.connection
    quote = connection.ops.quote_name
    for model_name, fields in ENCRYPTED_FIELDS.items():
        model = apps.get_model("antikor", model_name)
        table = quote(model._meta.db_table)
        for obj in model.objects.order_by("pk").iterator(chunk_size=BATCH):
            for name in fields:
                value = getattr(obj, name)
                if isinstance(value, (dict, list)):
                    value = json.dumps(value, ensure_ascii=False)
                column = quote(model._meta.get_field(name).column)
                with connection.cursor() as cursor:
                    cursor.execute(
                        f"UPDATE {table} SET {column} = %s WHERE id = %s",  # nosec B608 — имена из схемы модели
                        [crypto.decrypt(value), obj.pk],
                    )

    AppealMessage = apps.get_model("antikor", "AppealMessage")
    AppealMessage.objects.filter(sender_type="reviewer").update(direction="out")
    AppealMessage.objects.exclude(sender_type="reviewer").update(direction="in")

    Settings = apps.get_model("antikor", "TelegramBotSettings")
    for item in Settings.objects.all():
        ids = [part.strip() for part in (item.reviewer_ids or "").split(",") if part.strip().lstrip("-").isdigit()]
        if ids and item.operator_chat_id is None:
            item.operator_chat_id = int(ids[0])
            item.save(update_fields=["operator_chat_id"])


class Migration(migrations.Migration):
    dependencies = [("antikor", "0004_forum_topics_schema")]

    operations = [migrations.RunPython(forwards, backwards)]
