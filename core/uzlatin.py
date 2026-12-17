"""Узбекская латиница с буквами Ö, Ğ, Ş, Ç (по требованию заказчика).

Тексты на узбекском (латиница) пишутся новыми буквами:

    Oʻ / oʻ → Ö / ö      Gʻ / gʻ → Ğ / ğ      Sh / sh → Ş / ş      Ch / ch → Ç / ç

``to_new_latin`` переводит в них текст, набранный по-старому. Адреса сайтов и почты,
имена в Telegram (@имя), команды бота (/start), HTML-теги и подстановки вида {name}
и %(name)s не меняются. Повторное применение ничего не меняет.
"""

import re

# Знаки, которыми на практике пишут ʻ в oʻ и gʻ. Правильный — U+02BB (и похожий U+2018).
_PROPER_MARKS = "\u02bb\u2018"
# Апостроф, обратный апостроф, U+02BC, U+2019: могут быть и кавычкой, поэтому считаются
# частью буквы только перед следующей буквой (toʻg'ri → töğri, но 'Radio' не трогаем).
_LOOSE_MARKS = "'`\u02bc\u2019"

_LETTER = re.compile(
    rf"([OoGg])(?:[{_PROPER_MARKS}]|[{_LOOSE_MARKS}](?=[^\W\d_]))"  # oʻ, gʻ
    r"|([SsCc])([Hh])"  # sh, ch
)
_NEW = {"O": "Ö", "o": "ö", "G": "Ğ", "g": "ğ", "S": "Ş", "s": "ş", "C": "Ç", "c": "ç"}

# Фрагменты, которые нельзя менять.
_PROTECTED = re.compile(
    r"<[^>]*>"  # HTML-теги вместе с атрибутами
    r"|&#?\w+;"  # HTML-сущности
    r"|\b(?:https?|ftp)://[^\s<>\"]+"  # адреса сайтов
    r"|\bwww\.[^\s<>\"]+"
    r"|\b(?:t|telegram)\.me/[^\s<>\"]*"
    r"|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"  # почта
    r"|(?<![\w/])@\w+"  # имя в Telegram
    r"|(?<![\w/.])/[a-z_]+\b"  # команда бота
    r"|%\([^)\s]+\)[sdif]|%[sdif]"  # подстановки Python
    r"|\{[\w.]*\}"  # подстановки str.format
    r"|\{\{.*?\}\}|\{%.*?%\}"  # шаблоны Django
    r"|\b[\w-]+\.(?:uz|com|org|net|ru|io|me|gov)\b(?:/[^\s<>\"]*)?"  # домены
)


def _convert_plain(text: str) -> str:
    def replace(match: re.Match) -> str:
        if match.group(1):
            return _NEW[match.group(1)]
        return _NEW[match.group(2)]

    return _LETTER.sub(replace, text)


def to_new_latin(text: str | None) -> str | None:
    """Переводит узбекский латинский текст (в том числе HTML) в буквы Ö, Ğ, Ş, Ç."""
    if not text:
        return text
    parts = []
    position = 0
    for match in _PROTECTED.finditer(text):
        parts.append(_convert_plain(text[position : match.start()]))
        parts.append(match.group(0))
        position = match.end()
    parts.append(_convert_plain(text[position:]))
    return "".join(parts)


def needs_conversion(text: str | None) -> bool:
    return bool(text) and to_new_latin(text) != text
