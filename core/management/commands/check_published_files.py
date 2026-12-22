"""Сверка опубликованных файлов с реестром: не изменены ли они в обход CMS.

    python manage.py check_published_files                  # дополнить реестр и сверить все файлы
    python manage.py check_published_files --register-only  # только дополнить (при запуске сайта)

При расхождении команда завершается с ошибкой (код 1) и перечисляет файлы. Сами файлы она не изменяет.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from wagtail.models import Page, ReferenceIndex

from core.models import PublishedFile
from core.published_files import file_digest, register_all


class Command(BaseCommand):
    help = "Сверяет опубликованные изображения, документы и видео с реестром контрольных сумм."

    def add_arguments(self, parser):
        parser.add_argument("--register-only", action="store_true", help="Только дополнить реестр, без сверки.")

    def handle(self, *args, register_only, **options):
        if not register_only:
            published = Q(live=True) | Q(first_published_at__isnull=False)
            for page in Page.objects.filter(published).specific().iterator(chunk_size=200):
                ReferenceIndex.create_or_update_for_object(page)
        created, unreadable = register_all()
        self.stdout.write(f"Добавлено в реестр опубликованных файлов: {created}.")
        problems = [f"{obj._meta.verbose_name} №{obj.pk}, «{obj}»: файл не читается" for obj in unreadable]
        if register_only:
            for line in problems:
                self.stderr.write(self.style.WARNING(line))
            return

        records = PublishedFile.objects.filter(deleted_at=None).select_related("content_type").order_by("pk")
        for record in records:
            if problem := self.compare(record):
                problems.append(f"{record}: {problem}")
        for line in problems:
            self.stderr.write(self.style.ERROR(line))
        if problems:
            raise CommandError(
                f"Проблемы с опубликованными файлами: {len(problems)} из {len(records) + len(unreadable)}."
            )
        self.stdout.write(self.style.SUCCESS(f"Все опубликованные файлы без изменений: {len(records)}."))

    @staticmethod
    def compare(record) -> str:
        obj = record.content_type.model_class()._base_manager.filter(pk=record.object_id).first()
        if obj is None:
            return "запись удалена в обход CMS"
        if obj.file.name != record.name:
            return f"в базе указан другой файл ({obj.file.name})"
        try:
            return "" if file_digest(obj) == record.sha256 else "содержимое файла изменено"
        except OSError:
            return "файл отсутствует или не читается"
