"""Перевод БРВ и МРОТ в сумы: «до 50 БРВ» → «до 50 БРВ (22 000 000 сумов)».

Величины берутся только из настроек помощника. Если они не заполнены, текст не меняется.
"""

import re

from django.utils.translation import gettext

NBSP = "\u00a0"
CURRENCY = {"uz-latn": "söm", "uz-cyrl": "сўм", "ru": "сумов", "en": "soums"}

# Как размер помощи записан в ответах на каждом языке.
BASE_PATTERNS = {
    "uz-latn": re.compile(r"\bBHMning (\d+) baravar\w*"),
    "uz-cyrl": re.compile(r"\bБҲМнинг (\d+) баравар\w*"),
    "ru": re.compile(r"\b(\d+)[ \u00a0]БРВ\b"),
    "en": re.compile(r"\b(\d+)[ \u00a0]BCV\b"),
}
WAGE_PATTERNS = {
    "uz-latn": re.compile(r"\bMHTEKMning (\d+) baravar\w*"),
    "uz-cyrl": re.compile(r"\bМҲТЭКМнинг (\d+) баравар\w*"),
    "ru": re.compile(r"\b(\d+)[ \u00a0]МРОТ\b"),
    "en": re.compile(r"\b(\d+)[ \u00a0]minimum wages?\b"),
}


def amounts_may_change() -> str:
    return gettext("These amounts may change if the legislation changes.")


def money(value: int, lang: str) -> str:
    separator = "," if lang == "en" else NBSP
    return f"{value:,}".replace(",", separator) + NBSP + CURRENCY[lang]


class Converter:
    """Дописывает суммы в сумах и помнит, какие величины понадобились."""

    def __init__(self, options, lang: str):
        self.options, self.lang = options, lang
        self.used: set[str] = set()

    def text(self, text: str) -> str:
        for name, patterns in (("base_amount", BASE_PATTERNS), ("min_wage", WAGE_PATTERNS)):
            unit = getattr(self.options, name)
            if not unit:
                continue

            def add_sum(match, unit=unit, name=name):
                self.used.add(name)
                return f"{match.group(0)} ({money(int(match.group(1)) * unit, self.lang)})"

            text = patterns[self.lang].sub(add_sum, text)
        return text

    def blocks(self, blocks: list[dict]) -> list[dict]:
        for block in blocks:
            if block["type"] == "p":
                for run in block["runs"]:
                    run["t"] = self.text(run["t"])
            elif block["type"] in ("ul", "ol"):
                for item in block["items"]:
                    for run in item:
                        run["t"] = self.text(run["t"])
            elif block["type"] == "facts":
                for item in block["items"]:
                    item["value"] = self.text(item["value"])
        return blocks

    def note(self) -> list[dict]:
        """Пояснение, по каким величинам посчитаны суммы."""
        if not self.used:
            return []
        parts = []
        if "base_amount" in self.used:
            parts.append(gettext("1 BCV = %(amount)s") % {"amount": money(self.options.base_amount, self.lang)})
        if "min_wage" in self.used:
            parts.append(gettext("1 minimum wage = %(amount)s") % {"amount": money(self.options.min_wage, self.lang)})
        text = ", ".join(parts)
        if self.options.amounts_since:
            from core.templatetags.site_tags import ldate

            text += ". " + gettext("In force since %(date)s") % {"date": ldate(self.options.amounts_since)}
        text += ". " + amounts_may_change()
        note = {"type": "note", "text": text}
        if self.options.amounts_url:
            note["url"] = self.options.amounts_url
        return [note]
