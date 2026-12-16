"""Переводы интерфейса: полнота для всех языков сайта и актуальность скомпилированных .mo."""

from pathlib import Path

import polib
import pytest
from django.conf import settings

LOCALE_DIR = Path(settings.BASE_DIR) / "locale"
# Исходные строки в шаблонах написаны на английском, поэтому en может оставаться без msgstr.
TRANSLATED = ["uz_Latn", "uz_Cyrl", "ru"]
ALL = [*TRANSLATED, "en"]


def _po(locale: str) -> polib.POFile:
    return polib.pofile(str(LOCALE_DIR / locale / "LC_MESSAGES" / "django.po"))


def _key(entry) -> tuple[str | None, str]:
    return entry.msgctxt, entry.msgid


@pytest.mark.parametrize("locale", TRANSLATED)
def test_interface_is_fully_translated(locale):
    po = _po(locale)
    assert [e.msgid for e in po.untranslated_entries()] == []
    assert [e.msgid for e in po.fuzzy_entries()] == []
    assert len(po.translated_entries()) > 0


def test_all_languages_share_the_same_strings():
    reference = {_key(e) for e in _po("ru") if not e.obsolete}
    for locale in ALL:
        assert {_key(e) for e in _po(locale) if not e.obsolete} == reference, locale


@pytest.mark.parametrize("locale", ALL)
def test_compiled_catalog_matches_po(locale):
    """Файлы .mo хранятся в репозитории: после правки .po их нужно перекомпилировать."""
    expected = {_key(e): e.msgstr for e in _po(locale).translated_entries()}
    mo = polib.mofile(str(LOCALE_DIR / locale / "LC_MESSAGES" / "django.mo"))
    actual = {_key(e): e.msgstr for e in mo if e.msgid}
    assert actual == expected
