"""Описание четырёх языковых версий сайта.

Django знает только общий код ``uz``. Регистрируем варианты письменности
отдельно, чтобы ``get_language_info`` и hreflang выдавали корректные значения.
"""

from django.conf import settings
from django.conf.locale import LANG_INFO

LANGUAGE_META = {
    "uz-latn": {
        "name": "Uzbek (Latin)",
        "name_local": "Oʻzbekcha",
        "short": "Oʻz",
        "hreflang": "uz-Latn",
        "og_locale": "uz_UZ",
    },
    "uz-cyrl": {
        "name": "Uzbek (Cyrillic)",
        "name_local": "Ўзбекча",
        "short": "Ўз",
        "hreflang": "uz-Cyrl",
        "og_locale": "uz_UZ",
    },
    "ru": {"name": "Russian", "name_local": "Русский", "short": "Ru", "hreflang": "ru", "og_locale": "ru_RU"},
    "en": {"name": "English", "name_local": "English", "short": "En", "hreflang": "en", "og_locale": "en_US"},
}


def register_language_info() -> None:
    for code, meta in LANGUAGE_META.items():
        LANG_INFO.setdefault(
            code,
            {"bidi": False, "code": code, "name": meta["name"], "name_local": meta["name_local"]},
        )


def language_codes() -> list[str]:
    return [code for code, _name in settings.LANGUAGES]


def field_suffix(lang_code: str) -> str:
    """'uz-latn' -> 'uz_latn' — суффикс для полей с переводами."""
    return lang_code.replace("-", "_")
