"""Разделы и информационные страницы сайта.

Дерево страниц каждой языковой версии:

    Главная
    └── Раздел (SectionPage): «О Фонде», «Деятельность», «Пресс-центр» …
        └── Подраздел: информационная страница, список сотрудников, лента новостей,
            раздел документов, тендеры, календарь событий, контакты, ссылка на внешний сайт.

Разделы и подразделы создаются, переименовываются, переносятся, скрываются из меню
и удаляются в CMS («Страницы»). Порядок в меню — порядок страниц в дереве.
"""

from django.db import models
from django.http import HttpResponseRedirect
from modelcluster.fields import ParentalKey
from wagtail.admin.panels import FieldPanel, InlinePanel, MultiFieldPanel
from wagtail.fields import RichTextField, StreamField
from wagtail.models import Orderable, Page
from wagtail.search import index

from core.blocks import INLINE_FEATURES, BodyBlock
from core.icons import ICON_CHOICES

from .regions import build_region_map, region_choices

# Типы страниц, которые можно добавлять в раздел или в информационную страницу.
CONTENT_PAGE_TYPES = [
    "pages.StandardPage",
    "pages.PersonListPage",
    "pages.ContactPage",
    "pages.LinkPage",
    "news.NewsIndexPage",
    "news.EventIndexPage",
    "site_documents.DocumentIndexPage",
    "tenders.TenderIndexPage",
    "blog.BlogIndexPage",
]
CONTAINER_PAGE_TYPES = ["home.HomePage", "pages.SectionPage", "pages.StandardPage"]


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
    # Подраздел, в котором находится страница (она сама или её предок) — для свёрнутого меню на телефоне
    current = next((item for item in items if page.path.startswith(item.path)), None)
    return {"section": section.specific, "items": items, "current": current}


class SectionMenuMixin:
    """Боковое меню раздела в контексте шаблона."""

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        if getattr(self, "show_section_menu", True):
            context["section_menu"] = section_menu(self)
        return context


class SectionPage(Page):
    """Раздел главного меню («О Фонде», «Деятельность» …). Показывает свои подразделы карточками."""

    icon = models.CharField("Иконка", max_length=20, choices=ICON_CHOICES, default="info")
    intro = models.TextField("Краткое описание", blank=True, max_length=600)
    body = StreamField(
        BodyBlock(),
        blank=True,
        verbose_name="Дополнительное содержимое",
        help_text="Выводится под списком подразделов. Можно оставить пустым.",
    )

    content_panels = Page.content_panels + [FieldPanel("icon"), FieldPanel("intro"), FieldPanel("body")]
    search_fields = Page.search_fields + [index.SearchField("intro"), index.SearchField("body")]

    parent_page_types = ["home.HomePage"]
    subpage_types = CONTENT_PAGE_TYPES

    class Meta:
        verbose_name = "Раздел меню"
        verbose_name_plural = "Разделы меню"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["child_pages"] = self.get_children().live().public().in_menu().specific()
        return context


class StandardPage(SectionMenuMixin, Page):
    """Универсальная страница: «О Фонде», «Задачи и функции», «Банковские реквизиты» и т.д."""

    intro = models.TextField("Краткое описание", blank=True, max_length=600)
    body = StreamField(BodyBlock(), blank=True, verbose_name="Содержимое")
    show_children = models.BooleanField(
        "Показывать список подразделов",
        default=False,
        help_text="Под текстом страницы появится список её дочерних страниц.",
    )
    show_section_menu = models.BooleanField("Показывать меню раздела сбоку", default=True)

    content_panels = Page.content_panels + [FieldPanel("intro"), FieldPanel("body")]
    settings_panels = Page.settings_panels + [FieldPanel("show_children"), FieldPanel("show_section_menu")]
    search_fields = Page.search_fields + [index.SearchField("intro"), index.SearchField("body")]

    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = CONTENT_PAGE_TYPES

    class Meta:
        verbose_name = "Информационная страница"
        verbose_name_plural = "Информационные страницы"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        if self.show_children:
            context["child_pages"] = self.get_children().live().public().specific()
        return context


class ContactPage(SectionMenuMixin, Page):
    """Контакты. Телефоны, адрес и карта берутся из «Сведений о Фонде»."""

    intro = models.TextField("Краткое описание", blank=True, max_length=600)
    body = StreamField(BodyBlock(), blank=True, verbose_name="Дополнительная информация")

    content_panels = Page.content_panels + [FieldPanel("intro"), FieldPanel("body")]
    search_fields = Page.search_fields + [index.SearchField("intro"), index.SearchField("body")]

    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = []
    max_count_per_parent = 1

    class Meta:
        verbose_name = "Страница контактов"
        verbose_name_plural = "Страницы контактов"


class PersonListPage(SectionMenuMixin, Page):
    """Список сотрудников: «Руководство», «Центральный аппарат», «Региональные представители»."""

    intro = models.TextField("Краткое описание", blank=True, max_length=600)
    body = StreamField(
        BodyBlock(),
        blank=True,
        verbose_name="Дополнительная информация",
        help_text="Выводится под списком сотрудников.",
    )
    layout = models.CharField(
        "Вид списка",
        max_length=20,
        choices=[("grid", "Карточки в две колонки"), ("leaders", "Крупные карточки (руководство)")],
        default="grid",
    )

    content_panels = Page.content_panels + [
        FieldPanel("intro"),
        FieldPanel("layout"),
        InlinePanel("people", label="Сотрудники", heading="Сотрудники"),
        FieldPanel("body"),
    ]
    search_fields = Page.search_fields + [
        index.SearchField("intro"),
        index.SearchField("body"),
        index.RelatedFields("people", [index.SearchField("full_name"), index.SearchField("position")]),
    ]

    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = []

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        # Фото и их уменьшенные копии — одним запросом на весь список, а не по запросу на сотрудника
        people = list(self.people.select_related("photo").prefetch_related("photo__renditions"))
        context["people"] = people
        # Интерактивная карта — если у сотрудников указаны регионы
        context["region_map"] = build_region_map(people)
        return context

    class Meta:
        verbose_name = "Список сотрудников"
        verbose_name_plural = "Списки сотрудников"


class Person(Orderable):
    """Сотрудник в списке. Порядок задаётся перетаскиванием; группа — подзаголовок списка."""

    page = ParentalKey(PersonListPage, on_delete=models.CASCADE, related_name="people")
    group = models.CharField(
        "Группа",
        max_length=200,
        blank=True,
        help_text="Подразделение или регион, например «Андижанская область». "
        "Сотрудники с одинаковой группой, идущие подряд, выводятся под общим подзаголовком.",
    )
    region = models.CharField(
        "Регион на карте",
        max_length=20,
        blank=True,
        choices=region_choices(),
        help_text="Если у сотрудников указан регион, над списком появляется интерактивная карта "
        "Узбекистана: посетитель нажимает на свой регион и сразу видит представителя.",
    )
    full_name = models.CharField("Ф. И. О.", max_length=200)
    position = models.CharField("Должность", max_length=300)
    photo = models.ForeignKey(
        "wagtailimages.Image",
        verbose_name="Фотография",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    phone = models.CharField("Телефон", max_length=60, blank=True)
    email = models.EmailField("E-mail", blank=True)
    reception = models.CharField(
        "Приёмные дни",
        max_length=200,
        blank=True,
        help_text="Например: «Понедельник, 10:00–12:00».",
    )
    biography = RichTextField("Биография", blank=True, features=INLINE_FEATURES + ["ul", "ol"])

    panels = [
        FieldPanel("group"),
        FieldPanel("region"),
        MultiFieldPanel([FieldPanel("full_name"), FieldPanel("position"), FieldPanel("photo")], heading="Сотрудник"),
        MultiFieldPanel([FieldPanel("phone"), FieldPanel("email"), FieldPanel("reception")], heading="Контакты"),
        FieldPanel("biography"),
    ]

    class Meta(Orderable.Meta):
        verbose_name = "Сотрудник"
        verbose_name_plural = "Сотрудники"

    def __str__(self) -> str:
        return self.full_name


class LinkPage(Page):
    """Пункт меню, ведущий на внешний сайт (например, платформа «Онлайн махалла»)."""

    link_url = models.URLField("Адрес внешнего сайта", help_text="Например: https://online-mahalla.uz/")
    open_in_new_tab = models.BooleanField("Открывать в новой вкладке", default=True)

    content_panels = Page.content_panels + [FieldPanel("link_url"), FieldPanel("open_in_new_tab")]
    promote_panels = [MultiFieldPanel([FieldPanel("slug"), FieldPanel("show_in_menus")], heading="Меню")]
    search_fields = []

    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = []

    is_external_link = True

    class Meta:
        verbose_name = "Ссылка на внешний сайт"
        verbose_name_plural = "Ссылки на внешние сайты"

    def serve(self, request, *args, **kwargs):
        return HttpResponseRedirect(self.link_url)

    def get_sitemap_urls(self, request=None):
        return []
