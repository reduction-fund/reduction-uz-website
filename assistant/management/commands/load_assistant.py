"""Загрузка базы ответов помощника из каталога assistant/seed.

    python manage.py load_assistant          # загрузить или обновить
    python manage.py load_assistant --once   # только если эта версия файлов ещё не загружена

Ответы, изменённые или удалённые в админке, остаются как есть. Подробности — в assistant/seeding.py.
"""

from django.core.management.base import BaseCommand

from assistant.seeding import is_loaded, load


class Command(BaseCommand):
    help = "Загружает готовые ответы помощника, правовую основу и величины БРВ и МРОТ."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Не выполнять, если эта версия уже загружена.")

    def handle(self, *args, **options):
        if options["once"] and is_loaded():
            self.stdout.write("База помощника уже загружена — пропускаю.")
            return
        report = load()
        self.stdout.write(
            self.style.SUCCESS(
                "База помощника: создано {created}, обновлено {updated}, оставлено без изменений {kept}.".format(
                    **report
                )
            )
        )
