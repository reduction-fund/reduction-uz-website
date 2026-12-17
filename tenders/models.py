"""Тендеры и конкурсы: объявления о закупках и конкурсах с приёмом заявок до срока."""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page
from wagtail.search import index

from core.blocks import BodyBlock
from news.models import paginate
from pages.models import CONTAINER_PAGE_TYPES, SectionMenuMixin


class TenderStatus(models.TextChoices):
    OPEN = "open", _("Accepting applications")
    CLOSED = "closed", _("Applications closed")
    RESULTS = "results", _("Results announced")
    CANCELLED = "cancelled", _("Cancelled")


class TenderIndexPage(SectionMenuMixin, Page):
    intro = models.TextField("Краткое описание", blank=True, max_length=600)

    content_panels = Page.content_panels + [FieldPanel("intro")]
    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = ["tenders.TenderPage"]

    class Meta:
        verbose_name = "Раздел тендеров и конкурсов"
        verbose_name_plural = "Разделы тендеров и конкурсов"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        items = TenderPage.objects.live().public().child_of(self).order_by("-date", "-pk")
        status = request.GET.get("status")
        if status in TenderStatus.values:
            items = items.filter(status=status)
        else:
            status = None
        context["tenders"] = paginate(request, items, per_page=20)
        context["statuses"] = TenderStatus.choices
        context["active_status"] = status
        return context


class TenderPage(Page):
    number = models.CharField("Номер", max_length=60, blank=True)
    date = models.DateField("Дата объявления", default=timezone.localdate, db_index=True)
    deadline = models.DateTimeField("Приём заявок до", null=True, blank=True)
    status = models.CharField("Статус", max_length=20, choices=TenderStatus.choices, default=TenderStatus.OPEN)
    summary = models.TextField("Краткое описание", max_length=600, help_text="Предмет закупки или конкурса.")
    body = StreamField(
        BodyBlock(),
        blank=True,
        verbose_name="Подробности",
        help_text="Условия, требования к участникам, контакты. Файлы — блоком «Файлы для скачивания».",
    )

    content_panels = Page.content_panels + [
        MultiFieldPanel(
            [FieldPanel("number"), FieldPanel("date"), FieldPanel("deadline"), FieldPanel("status")],
            heading="Объявление",
        ),
        FieldPanel("summary"),
        FieldPanel("body"),
    ]
    search_fields = Page.search_fields + [index.SearchField("summary"), index.SearchField("body")]

    parent_page_types = ["tenders.TenderIndexPage"]
    subpage_types = []

    class Meta:
        verbose_name = "Тендер или конкурс"
        verbose_name_plural = "Тендеры и конкурсы"

    @property
    def intro(self) -> str:
        return self.summary
