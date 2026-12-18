"""Перенос постоянных разделов Фонда с gov.uz/mj (тексты, сотрудники, контакты).

    python manage.py import_govuz          # перенести (только пустые страницы и поля)
    python manage.py import_govuz --once   # то же, но только если перенос ещё не выполнялся

Заполненные страницы, списки сотрудников и поля настроек не изменяются. Подробности — в core/govuz.py.
"""

from django.core.management.base import BaseCommand

from core.govuz import IMPORT_NAME, find_homes, run_import
from core.models import ContentImport


class Command(BaseCommand):
    help = "Переносит постоянные разделы Фонда с gov.uz/mj: тексты страниц, сотрудников и контакты."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Не выполнять, если перенос уже был.")

    def handle(self, *args, **options):
        if options["once"] and ContentImport.objects.filter(name=IMPORT_NAME).exists():
            self.stdout.write("Перенос с gov.uz уже выполнен ранее — пропускаю.")
            return
        if not find_homes():
            self.stdout.write(self.style.WARNING("Нет главных страниц: сначала выполните bootstrap_site."))
            return
        report = run_import()
        for line in report.lines():
            self.stdout.write(line)
        if report.errors:
            # Отметку не ставим: после исправления данных перенос повторится и дозаполнит пустое.
            self.stdout.write(self.style.WARNING("Перенос с gov.uz выполнен с ошибками."))
            return
        ContentImport.objects.update_or_create(name=IMPORT_NAME, defaults={"report": "\n".join(report.lines())})
        self.stdout.write(self.style.SUCCESS("Перенос с gov.uz завершён."))
