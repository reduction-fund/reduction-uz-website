"""Переводит узбекскую латиницу в базе на буквы Ö, Ğ, Ş, Ç (см. core/uzlatin.py).

    python manage.py convert_uz_latin --dry-run   # только показать, что изменится
    python manage.py convert_uz_latin             # выполнить

Что меняется (только версия «Özbekça», uz-latn):
- страницы: заголовок, заголовок для поисковиков, описание, текстовые поля и блоки
  содержимого — и опубликованный вариант, и последняя редакция (черновик);
- поля «… (Özbekça)» и «…_uz_latn» в справочниках и в «Сведениях о Фонде».

Что не меняется: адреса страниц (slug), ссылки, почта, иконки, файлы и изображения,
обращения граждан в Telegram-боте. Команду можно запускать повторно: уже
переведённый текст остаётся как есть.
"""

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import models, transaction
from wagtail import blocks
from wagtail.contrib.typed_table_block.blocks import TypedTableBlock
from wagtail.fields import StreamField
from wagtail.models import Page

from core.uzlatin import to_new_latin

LANGUAGE = "uz-latn"
# Служебные поля страниц, которые нельзя менять: адрес, путь, иконка и т. п.
SKIP_FIELDS = {"slug", "url_path", "icon", "translation_key"}
# Подблоки, в которых хранится не текст для посетителя.
SKIP_BLOCKS = {"icon", "url", "anchor", "style"}
# Приложения, данные которых не трогаем: обращения граждан и переписка с ними.
SKIP_APPS = {"antikor"}


class DryRunRollbackError(Exception):
    """Откатывает транзакцию в режиме --dry-run."""


def convert_text(value):
    return to_new_latin(value) if isinstance(value, str) else value


def convert_block(block, value):
    """Переводит текст в «сырых» данных StreamField по описанию блоков."""
    if value is None:
        return value
    if isinstance(block, blocks.StreamBlock):
        result = []
        for child in value:
            child = dict(child)
            child_block = block.child_blocks.get(child.get("type"))
            if child_block is not None:
                child["value"] = convert_block(child_block, child.get("value"))
            result.append(child)
        return result
    if isinstance(block, blocks.ListBlock):
        result = []
        for item in value:
            if isinstance(item, dict) and item.get("type") == "item" and "value" in item:
                item = {**item, "value": convert_block(block.child_block, item["value"])}
            else:
                item = convert_block(block.child_block, item)
            result.append(item)
        return result
    if isinstance(block, blocks.StructBlock):
        if not isinstance(value, dict):
            return value
        result = dict(value)
        for name, child_block in block.child_blocks.items():
            if name in result and name not in SKIP_BLOCKS:
                result[name] = convert_block(child_block, result[name])
        return result
    if isinstance(block, TypedTableBlock):
        if not isinstance(value, dict):
            return value
        columns = value.get("columns") or []
        column_blocks = [block.child_blocks.get(column.get("type")) for column in columns]
        return {
            **value,
            "caption": convert_text(value.get("caption")),
            "columns": [{**column, "heading": convert_text(column.get("heading"))} for column in columns],
            "rows": [
                {
                    **row,
                    "values": [
                        convert_block(column_block, cell) if column_block is not None else cell
                        for column_block, cell in zip(column_blocks, row.get("values") or [], strict=False)
                    ],
                }
                for row in value.get("rows") or []
            ],
        }
    if isinstance(block, blocks.CharBlock | blocks.TextBlock | blocks.RichTextBlock):
        return convert_text(value)
    return value


def is_text_field(field) -> bool:
    return (
        isinstance(field, models.CharField | models.TextField)
        and not isinstance(field, models.URLField | models.EmailField | models.SlugField)
        and not field.choices
        and field.name not in SKIP_FIELDS
    )


def convert_instance(obj) -> list[str]:
    """Переводит текстовые поля объекта на месте; возвращает имена изменённых полей."""
    changed = []
    for field in obj._meta.concrete_fields:
        if isinstance(field, StreamField):
            value = getattr(obj, field.attname)
            raw = list(value.raw_data) if value is not None else []
            converted = convert_block(field.stream_block, [dict(item) for item in raw])
            if converted != raw:
                setattr(obj, field.attname, converted)
                changed.append(field.name)
        elif is_text_field(field):
            value = getattr(obj, field.attname)
            converted = convert_text(value)
            if converted != value:
                setattr(obj, field.attname, converted)
                changed.append(field.name)
    return changed


class Command(BaseCommand):
    help = "Переводит узбекскую латиницу на сайте на буквы Ö, Ğ, Ş, Ç (Oʻ→Ö, Gʻ→Ğ, Sh→Ş, Ch→Ç)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Только показать изменения, ничего не сохранять.")

    def handle(self, *args, dry_run=False, **options):
        self.examples = 0
        try:
            with transaction.atomic():
                pages = self.convert_pages()
                records = self.convert_multilingual_fields()
                if dry_run:
                    raise DryRunRollbackError
        except DryRunRollbackError:
            self.stdout.write(self.style.WARNING(f"Проверка: изменится страниц — {pages}, записей — {records}."))
            self.stdout.write("Ничего не сохранено. Запустите без --dry-run, чтобы применить.")
            return
        self.stdout.write(self.style.SUCCESS(f"Готово: изменено страниц — {pages}, записей — {records}."))

    def show(self, label, before, after):
        if self.examples < 25 and before != after:
            self.examples += 1
            self.stdout.write(f"  {label}: «{str(before)[:70]}» → «{str(after)[:70]}»")

    def convert_pages(self) -> int:
        count = 0
        for page in Page.objects.filter(locale__language_code=LANGUAGE).specific().iterator():
            title = page.title
            changed = convert_instance(page)
            revision = page.latest_revision
            draft_changed = False
            if revision is not None:
                draft = revision.as_object()
                if convert_instance(draft):
                    revision.content = draft.serializable_data()
                    revision.save(update_fields=["content"])
                    draft_changed = True
            if changed:
                page.save(clean=False, update_fields=changed)
            if changed or draft_changed:
                count += 1
                self.show(f"страница {page.pk}", title, page.title)
        return count

    def convert_multilingual_fields(self) -> int:
        count = 0
        for model in apps.get_models():
            if model._meta.app_label in SKIP_APPS or issubclass(model, Page):
                continue
            fields = [f for f in model._meta.concrete_fields if f.name.endswith("_uz_latn") and is_text_field(f)]
            if not fields:
                continue
            for obj in model.objects.all().iterator():
                changed = []
                for field in fields:
                    before = getattr(obj, field.attname)
                    after = convert_text(before)
                    if after != before:
                        setattr(obj, field.attname, after)
                        changed.append(field.name)
                        self.show(f"{model._meta.verbose_name} · {field.verbose_name}", before, after)
                if changed:
                    obj.save(update_fields=changed)
                    count += 1
        return count
