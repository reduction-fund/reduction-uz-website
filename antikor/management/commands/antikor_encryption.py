"""Обслуживание шифрования персональных данных обращений.

    python manage.py antikor_encryption generate-key  # новый ключ (выводится один раз — сохраните его)
    python manage.py antikor_encryption check         # ключ подходит ко всем записям?
    python manage.py antikor_encryption rotate        # перешифровать всё текущим ключом

Смена ключа: новый ключ — в ANTIKOR_ENCRYPTION_KEY, прежний — в ANTIKOR_ENCRYPTION_OLD_KEYS,
перезапуск, затем `rotate`; после этого прежний ключ можно убрать из .env.
Сами данные и ключи команда не выводит.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from antikor import crypto
from antikor.models import Appeal, AppealMessage, Chat

FIELDS = [(Appeal, ["full_name", "phone", "text"]), (AppealMessage, ["text"]), (Chat, ["draft"])]


class Command(BaseCommand):
    help = "Ключ шифрования обращений: generate-key, check, rotate."
    # Без ключа не проходит системная проверка antikor.E001 — а generate-key нужен именно тогда.
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["generate-key", "check", "rotate"])

    def handle(self, *args, action, **options):
        if action == "generate-key":
            self.stdout.write(crypto.generate_key())
            return
        try:
            crypto.validate_keys()
        except crypto.EncryptionKeyError as exc:
            raise CommandError(str(exc)) from None
        if action == "check":
            self.check_records()
        else:
            self.rotate()

    def check_records(self):
        failed = 0
        total = 0
        for model, fields in FIELDS:
            for pk in model.objects.values_list("pk", flat=True).iterator():
                total += 1
                try:
                    model.objects.only(*fields).get(pk=pk)
                except crypto.DecryptionError:
                    failed += 1
        if failed:
            raise CommandError(f"Не расшифровываются {failed} из {total} записей: ключ не подходит.")
        self.stdout.write(self.style.SUCCESS(f"Ключ подходит: проверено записей — {total}."))

    def rotate(self):
        count = 0
        for model, fields in FIELDS:
            with transaction.atomic():
                for obj in model.objects.select_for_update().order_by("pk").iterator(chunk_size=500):
                    obj.save(update_fields=fields)  # чтение — любым из ключей, запись — текущим
                    count += 1
        self.stdout.write(self.style.SUCCESS(f"Перешифровано записей: {count}. Прежний ключ можно убрать из .env."))
