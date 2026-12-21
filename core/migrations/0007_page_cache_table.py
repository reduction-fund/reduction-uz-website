"""Таблица общего кэша (CACHES → DatabaseCache) для кэша готовых страниц."""

from django.core.management import call_command
from django.db import migrations


def create_cache_table(apps, schema_editor):
    # Команда создаёт таблицы только для настроенных DatabaseCache и пропускает существующие:
    # в тестах (кэш в памяти) ничего не делает.
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0006_content_import"),
    ]

    operations = [
        migrations.RunPython(create_cache_table, migrations.RunPython.noop),
    ]
