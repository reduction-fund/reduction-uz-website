"""Документы: нормативные акты, постановления, отчёты и прочие официальные материалы."""

import re

from django.db import models
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page
from wagtail.search import index
from wagtail.snippets.models import register_snippet

from core.blocks import BodyBlock
from core.models import MultilingualNameMixin
from news.models import paginate
from pages.models import CONTAINER_PAGE_TYPES, SectionMenuMixin


@register_snippet
class DocumentCategory(MultilingualNameMixin, models.Model):
    slug = models.SlugField("Адрес (латиница)", max_length=80, unique=True)
    sort_order = models.PositiveSmallIntegerField("Порядок", default=0)

    panels = MultilingualNameMixin.name_panels + [FieldPanel("slug"), FieldPanel("sort_order")]

    class Meta:
        ordering = ["sort_order", "name_uz_latn"]
        verbose_name = "Вид документа"
        verbose_name_plural = "Виды документов"

    def __str__(self) -> str:
        return self.name_uz_latn


class DocumentIndexPage(SectionMenuMixin, Page):
    intro = models.TextField("Краткое описание", blank=True, max_length=600)
    show_on_home = models.BooleanField(
        "Показывать документы на главной странице",
        default=True,
        help_text="Снимите отметку для раздела утративших силу документов.",
    )
    body = StreamField(
        BodyBlock(),
        blank=True,
        verbose_name="Текст раздела",
        help_text="Выводится над списком документов: перечень актов со ссылками, таблицы отчётов и т. п.",
    )

    content_panels = Page.content_panels + [FieldPanel("intro"), FieldPanel("body")]
    search_fields = Page.search_fields + [index.SearchField("intro"), index.SearchField("body")]
    settings_panels = Page.settings_panels + [FieldPanel("show_on_home")]
    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = ["site_documents.DocumentPage"]
    template = "documents/document_index_page.html"

    class Meta:
        verbose_name = "Раздел документов"
        verbose_name_plural = "Разделы документов"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        items = (
            DocumentPage.objects.live()
            .public()
            .child_of(self)
            .select_related("category", "file")
            .order_by("-doc_date", "-first_published_at")
        )
        category = None
        slug = request.GET.get("category")
        if slug:
            category = DocumentCategory.objects.filter(slug=slug).first()
            if category is not None:
                items = items.filter(category=category)
        year = request.GET.get("year", "")
        # Только обычные цифры: isdigit() пропускает и «²²²²», а года 0000 в календаре нет.
        if re.fullmatch(r"[0-9]{4}", year) and year != "0000":
            items = items.filter(doc_date__year=int(year))
        else:
            year = ""
        context["documents_page"] = paginate(request, items, per_page=20)
        context["categories"] = DocumentCategory.objects.filter(
            documentpage__in=DocumentPage.objects.live().child_of(self)
        ).distinct()
        context["years"] = sorted(
            {
                d.year
                for d in DocumentPage.objects.live()
                .child_of(self)
                .exclude(doc_date=None)
                .values_list("doc_date", flat=True)
            },
            reverse=True,
        )
        context["active_category"] = category
        context["active_year"] = year
        return context


class DocumentPage(Page):
    """Карточка документа. На каждом языке может быть свой файл."""

    category = models.ForeignKey(
        DocumentCategory, verbose_name="Вид документа", null=True, blank=True, on_delete=models.SET_NULL
    )
    number = models.CharField("Номер", max_length=80, blank=True)
    doc_date = models.DateField("Дата принятия", null=True, blank=True, db_index=True)
    issuer = models.CharField("Принявший орган", max_length=255, blank=True)
    summary = models.TextField("Краткое описание", blank=True, max_length=1000)
    file = models.ForeignKey(
        "wagtaildocs.Document",
        verbose_name="Файл",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    source_url = models.URLField(
        "Официальный источник",
        blank=True,
        help_text="Например, ссылка на документ в Национальной базе данных законодательства (lex.uz).",
    )
    body = StreamField(BodyBlock(), blank=True, verbose_name="Дополнительный текст")

    content_panels = Page.content_panels + [
        MultiFieldPanel(
            [FieldPanel("category"), FieldPanel("number"), FieldPanel("doc_date"), FieldPanel("issuer")],
            heading="Реквизиты",
        ),
        FieldPanel("summary"),
        FieldPanel("file"),
        FieldPanel("source_url"),
        FieldPanel("body"),
    ]
    search_fields = Page.search_fields + [
        index.SearchField("number"),
        index.SearchField("summary"),
        index.SearchField("issuer"),
        index.SearchField("body"),
    ]

    parent_page_types = ["site_documents.DocumentIndexPage"]
    subpage_types = []
    template = "documents/document_page.html"

    class Meta:
        verbose_name = "Документ"
        verbose_name_plural = "Документы"
