"""Официальное наименование Фонда (как на gov.uz/mj).

Заменяет только пустое поле или прежнее наименование по умолчанию из
``bootstrap_site``: наименование, которое редактор ввёл сам, не меняется.
"""

from django.db import migrations

NEW = {
    "uz_latn": "Özbekiston Respublikasi Kambağallikni qisqartiriş davlat maqsadli jamğarmasi",
    "uz_cyrl": "Ўзбекистон Республикаси Камбағалликни қисқартириш давлат мақсадли жамғармаси",
    "ru": "Государственный целевой фонд сокращения бедности Республики Узбекистан",
    "en": "State Targeted Fund for Poverty Reduction of the Republic of Uzbekistan",
}

OLD = {
    "uz_latn": {
        "Kambağallikni qisqartiriş davlat maqsadli jamğarmasi",
        "Kambagʻallikni qisqartirish davlat maqsadli jamgʻarmasi",
        "Kambag'allikni qisqartirish davlat maqsadli jamg'armasi",
        "Kambag‘allikni qisqartirish davlat maqsadli jamg‘armasi",
    },
    "uz_cyrl": {"Камбағалликни қисқартириш давлат мақсадли жамғармаси"},
    "ru": {"Государственный целевой фонд по сокращению бедности"},
    "en": {"State Targeted Fund for Poverty Reduction"},
}


def forwards(apps, schema_editor):
    SiteSettings = apps.get_model("core", "SiteSettings")
    for settings in SiteSettings.objects.all():
        changed = []
        for suffix, name in NEW.items():
            field = f"org_name_{suffix}"
            current = (getattr(settings, field) or "").strip()
            if not current or current in OLD[suffix]:
                if current != name:
                    setattr(settings, field, name)
                    changed.append(field)
        if changed:
            settings.save(update_fields=changed)


class Migration(migrations.Migration):
    dependencies = [("core", "0004_fund_contacts")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
