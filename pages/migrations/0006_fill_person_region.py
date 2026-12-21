"""Заполняет «Регион на карте» у региональных представителей по названию подразделения.

Регион определяется по полям «Группа» и «Должность» («Управление по Андижанской области»
-> andijan) на четырёх языках. Заполняются только списки, где нашлось не меньше трёх
разных регионов, — то есть списки региональных представителей; руководство и центральный
аппарат не затрагиваются. Уже указанный регион не меняется.

Регион записывается и в сотрудников опубликованной страницы, и в последнюю и
опубликованную версии страницы: редактор CMS открывает именно версию, и без этого
при следующей публикации регионы бы стёрлись.
"""

import re

from django.db import migrations

# Копия правил из pages/regions.py на момент миграции (миграции не зависят от кода приложения).
_MARKS = re.compile("[\u02bb\u02bc\u2018\u2019'`]")
_KEYWORDS = (
    ("tashkent-city", ("toşkent şah", "toshkent shah", "тошкент шаҳ", "городу ташкент", "город ташкент",
                       "г. ташкент", "ташкентского город", "tashkent city", "city of tashkent")),
    ("tashkent-region", ("toşkent viloyat", "toshkent viloyat", "тошкент вилоят", "ташкентск", "tashkent region")),
    ("karakalpakstan", ("qoraqalpo", "қорақалпо", "каракалпак", "karakalpak")),
    ("andijan", ("andijon", "андижон", "андижан", "andijan")),
    ("bukhara", ("buxoro", "бухоро", "бухар", "bukhara")),
    ("jizzakh", ("jizzax", "жиззах", "джизак", "jizzakh", "djizak", "jizzak")),
    ("kashkadarya", ("qaşqadaryo", "qashqadaryo", "қашқадарё", "кашкадар", "kashkadar", "qashqadar")),
    ("navoi", ("navoiy", "навоий", "навои", "navoi")),
    ("namangan", ("namangan", "наманган")),
    ("samarkand", ("samarqand", "самарқанд", "самарканд", "samarkand")),
    ("surkhandarya", ("surxondaryo", "сурхондарё", "сурхандар", "surkhandar", "surkhondar")),
    ("syrdarya", ("sirdaryo", "сирдарё", "сырдар", "syrdar")),
    ("fergana", ("farğona", "fargona", "фарғона", "ферган", "fergana", "ferghana")),
    ("khorezm", ("xorazm", "хоразм", "хорезм", "khorezm")),
)
MIN_REGIONS = 3


def guess(*texts):
    for text in texts:
        value = _MARKS.sub("", (text or "").lower())
        for code, words in _KEYWORDS:
            if any(word in value for word in words):
                return code
    return ""


def fill(apps, schema_editor):
    PersonListPage = apps.get_model("pages", "PersonListPage")
    Person = apps.get_model("pages", "Person")
    Page = apps.get_model("wagtailcore", "Page")
    Revision = apps.get_model("wagtailcore", "Revision")

    for list_page in PersonListPage.objects.all():
        people = list(Person.objects.filter(page_id=list_page.pk))
        guesses = {person.pk: guess(person.group, person.position) for person in people}
        if len({code for code in guesses.values() if code}) < MIN_REGIONS:
            continue
        for person in people:
            if not person.region and guesses[person.pk]:
                person.region = guesses[person.pk]
                person.save(update_fields=["region"])

        page = Page.objects.get(pk=list_page.pk)
        for revision_id in {page.latest_revision_id, page.live_revision_id} - {None}:
            revision = Revision.objects.filter(pk=revision_id).first()
            if revision is None or not isinstance(revision.content, dict):
                continue
            changed = False
            for row in revision.content.get("people") or []:
                if isinstance(row, dict) and not row.get("region"):
                    code = guess(row.get("group"), row.get("position"))
                    if code:
                        row["region"] = code
                        changed = True
            if changed:
                revision.save(update_fields=["content"])


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0005_person_region"),
        ("wagtailcore", "0097_baselogentry_uuid_action_timestamp_indexes"),
    ]

    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
