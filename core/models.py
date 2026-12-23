"""Общие модели: настройки сайта и вспомогательные классы для переводов."""

from urllib.parse import urlparse

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import get_language
from wagtail.admin.panels import FieldPanel, MultiFieldPanel, ObjectList, TabbedInterface
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting

from .languages import LANGUAGE_META, field_suffix

LANG_LABELS = {code: meta["name_local"] for code, meta in LANGUAGE_META.items()}


def translated_value(obj, base: str, lang: str | None = None) -> str:
    """Значение поля ``<base>_<язык>`` для активного языка.

    Подстановки текста с другого языка нет: если перевода нет, вернётся
    пустая строка, и шаблон решает, что показать.
    """
    lang = (lang or get_language() or "").lower()
    if lang not in LANGUAGE_META:
        return ""
    return getattr(obj, f"{base}_{field_suffix(lang)}", "") or ""


class MultilingualNameMixin(models.Model):
    """Название на четырёх языках для справочников (категории и т.п.)."""

    name_uz_latn = models.CharField("Название (Özbekça)", max_length=150)
    name_uz_cyrl = models.CharField("Название (Ўзбекча)", max_length=150, blank=True)
    name_ru = models.CharField("Название (Русский)", max_length=150, blank=True)
    name_en = models.CharField("Название (English)", max_length=150, blank=True)

    name_panels = [
        FieldPanel("name_uz_latn"),
        FieldPanel("name_uz_cyrl"),
        FieldPanel("name_ru"),
        FieldPanel("name_en"),
    ]

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return self.name_uz_latn

    @property
    def name(self) -> str:
        return translated_value(self, "name") or self.name_uz_latn


def validate_map_embed_url(value: str) -> None:
    from django.conf import settings

    parsed = urlparse(value)
    allowed = {urlparse(src).netloc for src in settings.CSP_FRAME_SOURCES}
    if parsed.scheme != "https" or parsed.netloc not in allowed:
        raise ValidationError("Допускается только https-ссылка на карту Яндекс или Google (виджет для встраивания).")


@register_setting(icon="site")
class SiteSettings(BaseGenericSetting):
    """Сведения о Фонде, которые выводятся в шапке, подвале и на странице контактов.

    Контакты, адрес, часы работы и соцсети заполняет миграция
    ``core.0004_fund_contacts`` по официальным данным Фонда (gov.uz/mj),
    только если поле пустое. Дальше их ведёт ответственный сотрудник в админке.
    """

    # Наименование Фонда
    org_name_uz_latn = models.CharField("Полное наименование", max_length=255, blank=True)
    org_name_uz_cyrl = models.CharField("Полное наименование", max_length=255, blank=True)
    org_name_ru = models.CharField("Полное наименование", max_length=255, blank=True)
    org_name_en = models.CharField("Полное наименование", max_length=255, blank=True)

    org_short_name_uz_latn = models.CharField("Краткое наименование", max_length=120, blank=True)
    org_short_name_uz_cyrl = models.CharField("Краткое наименование", max_length=120, blank=True)
    org_short_name_ru = models.CharField("Краткое наименование", max_length=120, blank=True)
    org_short_name_en = models.CharField("Краткое наименование", max_length=120, blank=True)

    address_uz_latn = models.TextField("Адрес", blank=True)
    address_uz_cyrl = models.TextField("Адрес", blank=True)
    address_ru = models.TextField("Адрес", blank=True)
    address_en = models.TextField("Адрес", blank=True)

    working_hours_uz_latn = models.TextField("График работы", blank=True)
    working_hours_uz_cyrl = models.TextField("График работы", blank=True)
    working_hours_ru = models.TextField("График работы", blank=True)
    working_hours_en = models.TextField("График работы", blank=True)

    directions_uz_latn = models.TextField("Как добраться", blank=True, help_text="Метро, автобусы, ориентиры.")
    directions_uz_cyrl = models.TextField("Как добраться", blank=True, help_text="Метро, автобусы, ориентиры.")
    directions_ru = models.TextField("Как добраться", blank=True, help_text="Метро, автобусы, ориентиры.")
    directions_en = models.TextField("Как добраться", blank=True, help_text="Метро, автобусы, ориентиры.")

    # Контакты (общие для всех языков)
    phone = models.CharField("Телефон", max_length=50, blank=True)
    trust_phone = models.CharField("Телефон доверия", max_length=50, blank=True)
    fax = models.CharField("Факс", max_length=50, blank=True)
    email = models.EmailField("Электронная почта", blank=True)
    map_embed_url = models.URLField(
        "Карта (ссылка для встраивания)",
        blank=True,
        validators=[validate_map_embed_url],
        help_text="Например, https://yandex.uz/map-widget/v1/?... — из кнопки «Поделиться → Виджет».",
    )
    map_link = models.URLField("Ссылка на карту", blank=True)
    anticorruption_page = models.ForeignKey(
        "wagtailcore.Page",
        verbose_name="Страница «Обращение по противодействию коррупции»",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="На неё ведёт блок «Сообщите о коррупции» на главной. "
        "Выберите страницу на любом языке — посетитель попадёт на её перевод.",
    )

    # Официальные социальные сети
    telegram_url = models.URLField("Telegram", blank=True)
    instagram_url = models.URLField("Instagram", blank=True)
    facebook_url = models.URLField("Facebook", blank=True)
    youtube_url = models.URLField("YouTube", blank=True)
    x_url = models.URLField("X (Twitter)", blank=True)

    def _lang_panels(code: str):  # noqa: N805 — вызывается при определении класса
        suffix = field_suffix(code)
        return ObjectList(
            [
                FieldPanel(f"org_name_{suffix}"),
                FieldPanel(f"org_short_name_{suffix}"),
                FieldPanel(f"address_{suffix}"),
                FieldPanel(f"working_hours_{suffix}"),
                FieldPanel(f"directions_{suffix}"),
            ],
            heading=LANG_LABELS[code],
        )

    edit_handler = TabbedInterface(
        [
            _lang_panels("uz-latn"),
            _lang_panels("uz-cyrl"),
            _lang_panels("ru"),
            _lang_panels("en"),
            ObjectList(
                [
                    MultiFieldPanel(
                        [FieldPanel("phone"), FieldPanel("trust_phone"), FieldPanel("fax"), FieldPanel("email")],
                        heading="Связь",
                    ),
                    MultiFieldPanel([FieldPanel("map_embed_url"), FieldPanel("map_link")], heading="Карта"),
                    FieldPanel("anticorruption_page"),
                ],
                heading="Контакты",
            ),
            ObjectList(
                [
                    FieldPanel("telegram_url"),
                    FieldPanel("instagram_url"),
                    FieldPanel("facebook_url"),
                    FieldPanel("youtube_url"),
                    FieldPanel("x_url"),
                ],
                heading="Соцсети",
            ),
        ]
    )
    del _lang_panels

    class Meta:
        verbose_name = "Сведения о Фонде"

    # Значения для активного языка
    @property
    def org_name(self) -> str:
        return translated_value(self, "org_name")

    @property
    def org_short_name(self) -> str:
        return translated_value(self, "org_short_name")

    @property
    def address(self) -> str:
        return translated_value(self, "address")

    @property
    def working_hours(self) -> str:
        return translated_value(self, "working_hours")

    @property
    def directions(self) -> str:
        return translated_value(self, "directions")

    @property
    def social_links(self) -> list[dict]:
        items = [
            ("telegram", "Telegram", self.telegram_url),
            ("instagram", "Instagram", self.instagram_url),
            ("facebook", "Facebook", self.facebook_url),
            ("youtube", "YouTube", self.youtube_url),
            ("x", "X", self.x_url),
        ]
        return [{"key": key, "label": label, "url": url} for key, label, url in items if url]


class ContentImport(models.Model):
    """Отметка о выполненном разовом переносе содержимого (чтобы не повторять его при каждом запуске)."""

    name = models.CharField("Перенос", max_length=100, unique=True)
    applied_at = models.DateTimeField("Выполнен", auto_now_add=True)
    report = models.TextField("Итог", blank=True)

    class Meta:
        verbose_name = "Перенос содержимого"
        verbose_name_plural = "Переносы содержимого"

    def __str__(self) -> str:
        return self.name


class PublishedFile(models.Model):
    """Реестр опубликованных файлов: что именно и когда было показано на сайте (core/published_files.py).

    Запись остаётся и после удаления файла: по контрольной сумме можно подтвердить, какой
    документ был опубликован.
    """

    wagtail_reference_index_ignore = True

    content_type = models.ForeignKey(
        "contenttypes.ContentType", verbose_name="Тип", on_delete=models.CASCADE, related_name="+"
    )
    object_id = models.PositiveBigIntegerField("Номер объекта")
    name = models.CharField("Файл", max_length=255)
    sha256 = models.CharField("SHA-256", max_length=64)
    size = models.PositiveBigIntegerField("Размер, байт")
    published_at = models.DateTimeField("Впервые опубликован", default=timezone.now)
    deleted_at = models.DateTimeField("Удалён", null=True, blank=True)

    class Meta:
        verbose_name = "Опубликованный файл"
        verbose_name_plural = "Опубликованные файлы"
        constraints = [models.UniqueConstraint(fields=["content_type", "object_id"], name="core_published_file_unique")]

    def __str__(self) -> str:
        return f"{self.content_type.name} №{self.object_id}, {self.name}"
