"""Контакты и соцсети Фонда по данным заказчика (страница Фонда на gov.uz/mj).

Заполняются только пустые поля «Сведений о Фонде»: всё, что уже внесено
в админке, остаётся без изменений.
"""

from django.db import migrations

BUSES = "100, 11, 13, 32, 47, 76, 81, 103, 118, 126, 141, 196"

VALUES = {
    "phone": "+998 71 238 69 96",
    "trust_phone": "+998 71 238 69 96",
    "email": "info@reduction.uz",
    "telegram_url": "https://t.me/maqsadlijamgarma",
    "instagram_url": "https://www.instagram.com/maqsadlijamgarma/",
    "facebook_url": "https://www.facebook.com/maqsadlijamgarma",
    "youtube_url": "https://www.youtube.com/@Maqsadlijamgarma",
    "address_uz_latn": "100027, Toşkent şahri, Qoratoş köçasi, 1-uy",
    "address_uz_cyrl": "100027, Тошкент шаҳри, Қоратош кўчаси, 1-уй",
    "address_ru": "100027, город Ташкент, улица Караташ, дом 1",
    "address_en": "1 Qoratosh Street, Tashkent 100027, Uzbekistan",
    "working_hours_uz_latn": "Duşanba – juma: 9:00–18:00\nTuşlik: 13:00–14:00\nDam oliş kunlari: şanba, yakşanba",
    "working_hours_uz_cyrl": "Душанба – жума: 9:00–18:00\nТушлик: 13:00–14:00\nДам олиш кунлари: шанба, якшанба",
    "working_hours_ru": "Понедельник – пятница: 9:00–18:00\nОбед: 13:00–14:00\nВыходные дни: суббота, воскресенье",
    "working_hours_en": "Monday – Friday: 9:00–18:00\nLunch break: 13:00–14:00\nDays off: Saturday, Sunday",
    "directions_uz_latn": f"Metro: «Xalqlar döstligi» bekati.\nAvtobuslar: № {BUSES}.",
    "directions_uz_cyrl": f"Метро: «Халқлар дўстлиги» бекати.\nАвтобуслар: № {BUSES}.",
    "directions_ru": f"Метро: станция «Дружба народов».\nАвтобусы: № {BUSES}.",
    "directions_en": f"Metro: Xalqlar Do‘stligi (Friendship of Peoples) station.\nBuses: No. {BUSES}.",
}


def fill(apps, schema_editor):
    SiteSettings = apps.get_model("core", "SiteSettings")
    settings = SiteSettings.objects.first() or SiteSettings()
    changed = False
    for field, value in VALUES.items():
        if not getattr(settings, field):
            setattr(settings, field, value)
            changed = True
    if changed:
        settings.save()


class Migration(migrations.Migration):
    dependencies = [("core", "0003_directions")]

    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
