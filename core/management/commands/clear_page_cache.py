"""Сброс кэша готовых страниц (вызывается при каждом развёртывании)."""

from django.core.management.base import BaseCommand

from core.pagecache import bump_version


class Command(BaseCommand):
    help = "Сделать устаревшими все сохранённые копии страниц (например, после обновления шаблонов)."

    def handle(self, *args, **options):
        bump_version()
        self.stdout.write("Кэш страниц сброшен")
