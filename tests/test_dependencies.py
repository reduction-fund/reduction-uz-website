"""Временные исключения из проверки зависимостей (pip-audit в .github/workflows/ci.yml)."""

import importlib.metadata as metadata
import re
from pathlib import Path

import PIL
import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
PILLOW_CVE = "CVE-2026-137940"  # модуль ImageMath в Pillow 13.0.0


def pillow_users():
    """Код сайта, сам Pillow и все установленные пакеты, которые от него зависят."""
    for path in BASE_DIR.rglob("*.py"):
        parts = path.relative_to(BASE_DIR).parts
        if not parts[0].startswith(".") and parts[0] not in {"tests", "node_modules"}:
            yield path
    yield from (p for p in Path(PIL.__file__).parent.glob("*.py") if p.name != "ImageMath.py")
    for dist in metadata.distributions():
        if any(re.match(r"pillow\b", requirement, re.IGNORECASE) for requirement in dist.requires or []):
            yield from (Path(dist.locate_file(f)) for f in dist.files or [] if f.suffix == ".py")


def test_ignored_pillow_vulnerability_is_unreachable():
    ci = (BASE_DIR / ".github/workflows/ci.yml").read_text()
    if PILLOW_CVE not in ci:
        pytest.skip("исключение снято")
    assert metadata.version("pillow") == "13.0.0", (
        f"Pillow обновлён: уберите --ignore-vuln {PILLOW_CVE} из ci.yml и этот тест, если новая версия исправлена"
    )
    files = [path for path in pillow_users() if path.exists()]
    assert any("wagtail" in path.parts for path in files) and any("willow" in path.parts for path in files)
    # Тесты и вспомогательные файлы пакетов тоже читаем: лишняя находка безопаснее пропущенной.
    assert [str(path) for path in files if b"ImageMath" in path.read_bytes()] == []
