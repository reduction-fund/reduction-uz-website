"""Информационные страницы: универсальная страница раздела и страница контактов."""

from django.db import models
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page
from wagtail.search import index

from core.blocks import BodyBlock

SECTION_CHILD_TYPES = [
    "pages.StandardPage",
    "pages.ContactPage",
    "news.NewsIndexPage",
    "site_documents.DocumentIndexPage",
]


class StandardPage(Page):
    """Универсальная страница: «О Фонде», «Цели и задачи», «Структура» и т.д."""

    intro = models.TextField("Краткое описание", blank=True, max_length=600)
    body = StreamField(BodyBlock(), blank=True, verbose_name="Содержимое")
    show_children = models.BooleanField(
        "Показывать список подразделов",
        default=False,
        help_text="Под текстом страницы появится список её дочерних страниц.",
    )
    show_section_menu = models.BooleanField(
        "Показывать меню раздела сбоку",
        default=True,
    )

    content_panels = Page.content_panels + [
        FieldPanel("intro"),
        FieldPanel("body"),
    ]
    settings_panels = Page.settings_panels + [
        FieldPanel("show_children"),
        FieldPanel("show_section_menu"),
    ]
    search_fields = Page.search_fields + [
        index.SearchField("intro"),
        index.SearchField("body"),
    ]

    parent_page_types = ["home.HomePage", "pages.StandardPage"]
    subpage_types = SECTION_CHILD_TYPES

    class Meta:
        verbose_name = "Информационная страница"
        verbose_name_plural = "Информационные страницы"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        if self.show_children:
            context["child_pages"] = self.get_children().live().public().specific()
        if self.show_section_menu:
            context["section_menu"] = section_menu(self)
        return context


class ContactPage(Page):
    """Контакты. Телефоны, адрес и карта берутся из «Сведений о Фонде»."""

    intro = models.TextField("Краткое описание", blank=True, max_length=600)
    body = StreamField(BodyBlock(), blank=True, verbose_name="Дополнительная информация")

    content_panels = Page.content_panels + [FieldPanel("intro"), FieldPanel("body")]
    search_fields = Page.search_fields + [index.SearchField("intro"), index.SearchField("body")]

    parent_page_types = ["home.HomePage", "pages.StandardPage"]
    subpage_types = []
    max_count_per_parent = 1

    class Meta:
        verbose_name = "Страница контактов"


def section_menu(page: Page) -> dict | None:
    """Меню раздела верхнего уровня, к которому относится страница."""
    # depth 3 — разделы первого уровня под главной страницей языка
    if page.depth < 3:
        return None
    section = page if page.depth == 3 else page.get_ancestors().filter(depth=3).first()
    if section is None:
        return None
    items = list(section.get_children().live().public().in_menu().specific())
    if not items:
        return None
    return {"section": section.specific, "items": items}
