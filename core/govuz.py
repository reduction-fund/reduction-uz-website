"""Разовый перенос постоянных разделов со страницы Фонда на gov.uz/mj.

Данные лежат в core/govuz_content/ (подготовлены заранее и проверены):

* pages.json    — тексты 21 страницы на четырёх языках в формате блоков StreamField;
* people.json   — руководство, центральный аппарат и региональные представители;
* settings.json — адрес, режим работы, проезд, телефоны, e-mail, координаты на карте;
* photos/, logos/ — фотографии сотрудников и логотипы партнёров.

Правила переноса (ничего не затирается):

* текст страницы заполняется, только если у страницы ещё нет содержимого;
* сотрудники добавляются, только если список сотрудников страницы пуст;
* в «Настройки сайта» записываются только пустые поля;
* каждая изменённая страница сохраняется новой ревизией и публикуется — прежнее
  состояние остаётся в истории ревизий Wagtail.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from django.core.files.images import ImageFile
from django.db import transaction
from wagtail.models import Collection, Page

logger = logging.getLogger(__name__)

CONTENT_DIR = Path(__file__).resolve().parent / "govuz_content"
IMPORT_NAME = "govuz-mj-permanent-sections"
COLLECTION_NAME = "Перенесено с gov.uz"
LANGS = ("uz-latn", "uz-cyrl", "ru", "en")

# Страницы, которые Фонд опубликовал на gov.uz только на узбекском (латиница):
# на остальных языках показываем то же содержимое с пометкой.
ONLY_UZ_NOTICE = {
    "uz-cyrl": "Ушбу бўлим Жамғарма томонидан фақат ўзбек тилида (лотин ёзувида) эълон қилинган.",
    "ru": "Этот раздел опубликован Фондом только на узбекском языке.",
    "en": "This section has been published by the Fund in Uzbek only.",
}
LEADERS_PAGE = "fund/leadership"
REGIONAL_PAGE = "fund/regional-representatives"


@dataclass
class ImportReport:
    pages: list[str] = field(default_factory=list)
    people: list[str] = field(default_factory=list)
    settings: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.pages or self.people or self.settings)

    def lines(self) -> list[str]:
        out = [
            f"Страниц заполнено: {len(self.pages)}",
            f"Списков сотрудников заполнено: {len(self.people)}",
            f"Полей настроек заполнено: {len(self.settings)}",
        ]
        out += [f"  пропущено: {item}" for item in self.skipped]
        out += [f"  ОШИБКА: {item}" for item in self.errors]
        return out


def load(name: str):
    return json.loads((CONTENT_DIR / name).read_text(encoding="utf-8"))


def find_homes() -> dict[str, Page]:
    from home.models import HomePage

    homes = {}
    for code in LANGS:
        home = HomePage.objects.filter(locale__language_code=code).order_by("path").first()
        if home:
            homes[code] = home
    return homes


def find_page(home: Page, path: str) -> Page | None:
    page = home
    for slug in path.split("/"):
        page = Page.objects.child_of(page).filter(slug=slug).first()
        if page is None:
            return None
    return page.specific


class ImageStore:
    """Картинки из core/govuz_content: каждый файл загружается в Wagtail один раз."""

    def __init__(self):
        self._cache: dict[str, int] = {}
        self._collection = None

    def collection(self):
        if self._collection is None:
            root = Collection.get_first_root_node()
            self._collection = root.get_children().filter(name=COLLECTION_NAME).first() or root.add_child(
                name=COLLECTION_NAME
            )
        return self._collection

    def get(self, relative: str, title: str) -> int | None:
        from wagtail.images import get_image_model

        if relative in self._cache:
            return self._cache[relative]
        path = (CONTENT_DIR / relative).resolve()
        if CONTENT_DIR not in path.parents or not path.is_file():
            logger.warning("Нет файла %s", relative)
            return None
        image_model = get_image_model()
        with path.open("rb") as fh:
            image = image_model(title=title[:255], collection=self.collection())
            image.file.save(f"govuz-{path.name}", ImageFile(fh, name=path.name), save=False)
            image.save()
        self._cache[relative] = image.pk
        return image.pk


def resolve_images(value, images: ImageStore):
    """Заменяет {"__image__": "logos/x.png", "title": ...} на id картинки Wagtail."""
    if isinstance(value, dict):
        if "__image__" in value:
            return images.get(value["__image__"], value.get("title") or value["__image__"])
        return {key: resolve_images(item, images) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve_images(item, images) for item in value]
    return value


def with_ids(blocks: list[dict]) -> list[dict]:
    return [{"type": block["type"], "value": block["value"], "id": str(uuid.uuid4())} for block in blocks]


def body_for(entry: dict, lang: str) -> list[dict]:
    body = entry["body"].get(lang)
    if body is not None:
        return body
    body = entry["body"].get("uz-latn") or []
    if entry.get("only_uz_latn") and lang in ONLY_UZ_NOTICE:
        notice = {"type": "notice", "value": {"style": "info", "text": f"<p>{ONLY_UZ_NOTICE[lang]}</p>"}}
        return [notice, *body]
    return body


def publish(page: Page, user=None) -> None:
    revision = page.save_revision(user=user, log_action=True)
    revision.publish(user=user)


def import_pages(homes, report: ImportReport, images: ImageStore, user=None) -> None:
    for path, entry in load("pages.json").items():
        for lang, home in homes.items():
            label = f"{lang}/{path}"
            page = find_page(home, path)
            if page is None:
                report.skipped.append(f"{label}: страница не найдена")
                continue
            if not hasattr(page, "body"):
                report.skipped.append(f"{label}: у страницы нет поля текста")
                continue
            if len(page.body):
                report.skipped.append(f"{label}: уже есть содержимое")
                continue
            raw = with_ids(resolve_images(body_for(entry, lang), images))
            stream_block = page.body.stream_block
            try:
                value = stream_block.to_python(raw)
                stream_block.clean(value)
            except Exception as exc:  # noqa: BLE001 — одна страница не должна останавливать перенос
                report.errors.append(f"{label}: {exc}")
                continue
            page.body = value
            publish(page, user)
            report.pages.append(label)


def import_people(homes, report: ImportReport, images: ImageStore, user=None) -> None:
    from pages.models import Person
    from pages.regions import guess_region

    for path, entry in load("people.json").items():
        for lang, home in homes.items():
            label = f"{lang}/{path}"
            page = find_page(home, path)
            if page is None or not hasattr(page, "people"):
                report.skipped.append(f"{label}: страница сотрудников не найдена")
                continue
            if page.people.exists():
                report.skipped.append(f"{label}: сотрудники уже внесены")
                continue
            for order, row in enumerate(entry["people"].get(lang, [])):
                photo_id = images.get(row["photo"], row["full_name"]) if row.get("photo") else None
                Person.objects.create(
                    page=page,
                    sort_order=order,
                    group=row["group"][:200],
                    # Регион для интерактивной карты — по названию территориального управления
                    region=guess_region(row["group"], row["position"]) if path == REGIONAL_PAGE else "",
                    full_name=row["full_name"][:200],
                    position=row["position"][:300],
                    photo_id=photo_id,
                    phone=row["phone"][:60],
                    email=row["email"],
                    reception=row["reception"][:200],
                    biography=row["biography"],
                )
            page = page.__class__.objects.get(pk=page.pk)
            if path == LEADERS_PAGE:
                page.layout = "leaders"
            publish(page, user)
            report.people.append(label)


def map_urls(map_data: dict) -> tuple[str, str]:
    lat, lon, zoom = map_data["latitude"], map_data["longitude"], map_data.get("zoom") or "16"
    point = f"{lon}%2C{lat}"
    embed = f"https://yandex.uz/map-widget/v1/?ll={point}&z={zoom}&pt={point}%2Cpm2rdm"
    link = f"https://yandex.uz/maps/?ll={point}&z={zoom}&pt={point}"
    return embed, link


def import_settings(report: ImportReport) -> None:
    from core.models import SiteSettings

    site_settings = SiteSettings.load()
    data = load("settings.json")
    values = {key: value for key, value in data.items() if key != "map"}
    if data.get("map"):
        values["map_embed_url"], values["map_link"] = map_urls(data["map"])
    changed = []
    for name, value in values.items():
        if hasattr(site_settings, name) and value and not getattr(site_settings, name):
            setattr(site_settings, name, value)
            changed.append(name)
    if changed:
        site_settings.full_clean()
        site_settings.save()
    report.settings.extend(changed)


def run_import(user=None, *, pages=True, people=True, settings=True) -> ImportReport:
    report = ImportReport()
    homes = find_homes()
    if not homes:
        report.skipped.append("нет главных страниц — сначала выполните bootstrap_site")
        return report
    images = ImageStore()
    with transaction.atomic():
        if pages:
            import_pages(homes, report, images, user)
        if people:
            import_people(homes, report, images, user)
        if settings:
            import_settings(report)
    return report
