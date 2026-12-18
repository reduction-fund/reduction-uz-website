"""Полный справочник в docs/ADMINISTRATIVE_DIVISIONS.md совпадает с antikor/districts.py."""

import re
from pathlib import Path

from antikor import districts, texts

DOC = Path(__file__).resolve().parent.parent / "docs" / "ADMINISTRATIVE_DIVISIONS.md"
LANGS = ("ru", "uz-latn", "uz-cyrl", "en")
HEADING = re.compile(r"^### (.+) — районов: (\d+), городов: (\d+)$")


def doc_tables() -> dict[str, tuple[int, int, list[list[str]]]]:
    """{заголовок региона: (районов, городов, строки таблицы)} из раздела 8."""
    text = DOC.read_text(encoding="utf-8").split("## 8. Полный справочник", 1)[1]
    tables, current = {}, None
    for line in text.splitlines():
        if match := HEADING.match(line):
            current = match.group(1)
            tables[current] = (int(match.group(2)), int(match.group(3)), [])
        elif current and line.startswith("| `"):
            tables[current][2].append([cell.strip() for cell in line.strip("|").split("|")])
    return tables


def bot_order(region: str) -> list[str]:
    """Коды в порядке кнопок на русском; район в составе города — сразу после города."""
    order = []
    for row in districts.district_rows(region, "ru"):
        for _label, code in row:
            order.append(code)
            order += [c for city_row in districts.city_district_rows(region, code, "ru") for _l, c in city_row]
    return order


def test_doc_lists_every_region_once():
    titles = {
        texts.region_name(region, "ru")[0].upper() + texts.region_name(region, "ru")[1:]: region
        for region in texts.REGION_CODES
    }
    assert set(doc_tables()) == set(titles)


def test_doc_table_matches_code():
    tables = doc_tables()
    total = 0
    for region in texts.REGION_CODES:
        title = texts.region_name(region, "ru")
        district_count, city_count, rows = tables[title[0].upper() + title[1:]]
        items = {code: (kind, names) for code, kind, names in districts.districts(region)}
        codes = [row[0].strip("`") for row in rows]

        assert codes == bot_order(region), region  # тот же состав и порядок, что и кнопки
        assert len(set(codes)) == len(codes), region
        assert district_count == sum(1 for kind, _n in items.values() if kind == districts.DISTRICT)
        assert city_count == sum(1 for kind, _n in items.values() if kind == districts.CITY)
        in_city = set(districts.city_districts(region, "namangan_city"))
        for row in rows:
            code, kind_label, *names = row[0].strip("`"), row[1], *row[2:6]
            kind, expected = items[code]
            label = "город" if kind == districts.CITY else "район в составе города" if code in in_city else "район"
            assert kind_label == label, code
            assert names == [expected[lang][1] for lang in LANGS], code
            assert row[6], code  # у каждого пункта указаны акты
        total += len(rows)
    assert total == 208
