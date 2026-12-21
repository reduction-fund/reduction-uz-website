"""Регионы Узбекистана: названия на четырёх языках и данные для интерактивной карты.

Карта выводится на странице «Список сотрудников», если хотя бы у одного сотрудника
указан регион (поле «Регион на карте»). Посетитель нажимает на свой регион и сразу
видит представителя — без прокрутки списка.
"""

import re
from dataclasses import dataclass

from django.utils import translation

from .uzmap import CENTERS, SHAPES, VIEWBOX


@dataclass(frozen=True)
class Region:
    code: str
    names: dict[str, str]  # полное название: язык -> текст
    short: dict[str, str]  # подпись на карте
    label: tuple[float, float] | None = None  # точка подписи, если центр неудачный
    small: bool = False  # мелкий регион: подпись меньше

    def name(self, lang: str) -> str:
        return self.names.get(lang) or self.names["ru"]

    def short_name(self, lang: str) -> str:
        return self.short.get(lang) or self.name(lang)


def _r(code, full, short, label=None, small=False) -> Region:
    langs = ("uz-latn", "uz-cyrl", "ru", "en")
    return Region(code, dict(zip(langs, full, strict=True)), dict(zip(langs, short, strict=True)), label, small)


# Порядок — как в официальных списках территориальных управлений.
REGIONS: tuple[Region, ...] = (
    _r(
        "karakalpakstan",
        (
            "Qoraqalpoğiston Respublikasi",
            "Қорақалпоғистон Республикаси",
            "Республика Каракалпакстан",
            "Republic of Karakalpakstan",
        ),
        ("Qoraqalpoğiston", "Қорақалпоғистон", "Каракалпакстан", "Karakalpakstan"),
    ),
    _r(
        "andijan",
        ("Andijon viloyati", "Андижон вилояти", "Андижанская область", "Andijan Region"),
        ("Andijon", "Андижон", "Андижан", "Andijan"),
        small=True,
    ),
    _r(
        "bukhara",
        ("Buxoro viloyati", "Бухоро вилояти", "Бухарская область", "Bukhara Region"),
        ("Buxoro", "Бухоро", "Бухара", "Bukhara"),
    ),
    _r(
        "jizzakh",
        ("Jizzax viloyati", "Жиззах вилояти", "Джизакская область", "Jizzakh Region"),
        ("Jizzax", "Жиззах", "Джизак", "Jizzakh"),
    ),
    _r(
        "kashkadarya",
        ("Qaşqadaryo viloyati", "Қашқадарё вилояти", "Кашкадарьинская область", "Kashkadarya Region"),
        ("Qaşqadaryo", "Қашқадарё", "Кашкадарья", "Kashkadarya"),
    ),
    _r(
        "navoi",
        ("Navoiy viloyati", "Навоий вилояти", "Навоийская область", "Navoi Region"),
        ("Navoiy", "Навоий", "Навои", "Navoi"),
    ),
    _r(
        "namangan",
        ("Namangan viloyati", "Наманган вилояти", "Наманганская область", "Namangan Region"),
        ("Namangan", "Наманган", "Наманган", "Namangan"),
        small=True,
    ),
    _r(
        "samarkand",
        ("Samarqand viloyati", "Самарқанд вилояти", "Самаркандская область", "Samarkand Region"),
        ("Samarqand", "Самарқанд", "Самарканд", "Samarkand"),
    ),
    _r(
        "surkhandarya",
        ("Surxondaryo viloyati", "Сурхондарё вилояти", "Сурхандарьинская область", "Surkhandarya Region"),
        ("Surxondaryo", "Сурхондарё", "Сурхандарья", "Surkhandarya"),
    ),
    _r(
        "syrdarya",
        ("Sirdaryo viloyati", "Сирдарё вилояти", "Сырдарьинская область", "Syrdarya Region"),
        ("Sirdaryo", "Сирдарё", "Сырдарья", "Syrdarya"),
        small=True,
    ),
    _r(
        "fergana",
        ("Farğona viloyati", "Фарғона вилояти", "Ферганская область", "Fergana Region"),
        ("Farğona", "Фарғона", "Фергана", "Fergana"),
        small=True,
    ),
    _r(
        "tashkent-region",
        ("Toşkent viloyati", "Тошкент вилояти", "Ташкентская область", "Tashkent Region"),
        ("Toşkent viloyati", "Тошкент вилояти", "Ташкентская обл.", "Tashkent Region"),
        small=True,
    ),
    _r(
        "khorezm",
        ("Xorazm viloyati", "Хоразм вилояти", "Хорезмская область", "Khorezm Region"),
        ("Xorazm", "Хоразм", "Хорезм", "Khorezm"),
        small=True,
    ),
    _r(
        "tashkent-city",
        ("Toşkent şahri", "Тошкент шаҳри", "город Ташкент", "Tashkent City"),
        ("Toşkent", "Тошкент", "Ташкент", "Tashkent"),
        small=True,
    ),
)
BY_CODE = {region.code: region for region in REGIONS}

# Точки подписей, где центр региона неудачен (координаты VIEWBOX)
LABELS = {
    "navoi": (470.0, 282.0),
    "tashkent-region": (838.0, 285.0),
    "tashkent-city": (752.0, 334.0),  # подпись слева от маркера
    "syrdarya": (733.0, 397.0),
    "khorezm": (300.0, 330.0),
}


def region_choices() -> list[tuple[str, str]]:
    """Варианты для поля модели: подписи на русском — как весь интерфейс CMS."""
    return [(region.code, region.names["ru"]) for region in REGIONS]


# --- Определение региона по тексту («Управление по Андижанской области» -> andijan) ---

_MARKS = re.compile("[\u02bb\u02bc\u2018\u2019'`]")
# Город Ташкент проверяется раньше области: в обоих названиях есть «Ташкент».
_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "tashkent-city",
        (
            "toşkent şah",
            "toshkent shah",
            "тошкент шаҳ",
            "городу ташкент",
            "город ташкент",
            "г. ташкент",
            "ташкентского город",
            "tashkent city",
            "city of tashkent",
        ),
    ),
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


def guess_region(*texts: str) -> str:
    """Код региона по названию подразделения или должности; '' — если не удалось определить."""
    for text in texts:
        value = _MARKS.sub("", (text or "").lower())
        for code, words in _KEYWORDS:
            if any(word in value for word in words):
                return code
    return ""


# --- Данные для шаблона ---


def build_region_map(people, lang: str | None = None) -> dict | None:
    """Регионы для карты: контур, подпись и сотрудники каждого региона.

    None — если ни у одного сотрудника регион не указан (карта не нужна).
    """
    lang = lang or translation.get_language() or "ru"
    by_region: dict[str, list] = {}
    for person in people:
        if person.region in BY_CODE:
            by_region.setdefault(person.region, []).append(person)
    if not by_region:
        return None
    items = []
    for region in REGIONS:
        members = by_region.get(region.code, [])
        x, y = LABELS.get(region.code) or CENTERS[region.code]
        items.append(
            {
                "code": region.code,
                "name": region.name(lang),
                "short": region.short_name(lang),
                "d": SHAPES[region.code],
                "label_x": x,
                "label_y": y,
                "small": region.small,
                "people": members,
                "anchor": f"person-{members[0].pk}" if members else "",
            }
        )
    city = CENTERS["tashkent-city"]
    return {
        "viewbox": VIEWBOX,
        "regions": items,
        # Регионы с представителями — для выпадающего списка (в порядке REGIONS)
        "options": [item for item in items if item["people"]],
        "city": {"x": city[0], "y": city[1], "item": next(i for i in items if i["code"] == "tashkent-city")},
    }
