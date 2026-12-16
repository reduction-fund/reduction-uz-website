"""Главная страница. Одна на каждую языковую версию сайта."""

from django.db import models
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.fields import RichTextField, StreamField
from wagtail.models import Page
from wagtail.search import index

from core.blocks import INLINE_FEATURES, BodyBlock


class HomePage(Page):
    hero_title = models.CharField(
        "Заголовок главного блока",
        max_length=255,
        blank=True,
        help_text="Если пусто — выводится полное наименование Фонда из «Сведений о Фонде».",
    )
    hero_text = models.TextField("Текст главного блока", blank=True, max_length=600)
    announcement = RichTextField(
        "Срочное объявление",
        blank=True,
        features=INLINE_FEATURES,
        help_text="Выводится заметной плашкой вверху главной страницы. Оставьте пустым, если объявления нет.",
    )
    news_count = models.PositiveSmallIntegerField("Количество новостей на главной", default=6)
    documents_count = models.PositiveSmallIntegerField("Количество документов на главной", default=5)
    body = StreamField(
        BodyBlock(),
        blank=True,
        verbose_name="Дополнительные блоки",
        help_text="Направления деятельности, полезные ссылки и другие блоки. Порядок меняется перетаскиванием.",
    )

    content_panels = Page.content_panels + [
        MultiFieldPanel([FieldPanel("hero_title"), FieldPanel("hero_text")], heading="Главный блок"),
        FieldPanel("announcement"),
        MultiFieldPanel([FieldPanel("news_count"), FieldPanel("documents_count")], heading="Ленты"),
        FieldPanel("body"),
    ]
    search_fields = Page.search_fields + [index.SearchField("hero_text"), index.SearchField("body")]

    parent_page_types = ["wagtailcore.Page"]
    subpage_types = [
        "pages.StandardPage",
        "pages.ContactPage",
        "news.NewsIndexPage",
        "site_documents.DocumentIndexPage",
    ]

    class Meta:
        verbose_name = "Главная страница"

    def get_context(self, request, *args, **kwargs):
        from documents.models import DocumentIndexPage, DocumentPage
        from news.models import NewsIndexPage, NewsPage

        context = super().get_context(request, *args, **kwargs)
        news = NewsPage.objects.live().public().filter(locale=self.locale).select_related("cover").order_by("-date")
        if self.news_count:
            featured = news.filter(is_featured=True).first() or news.first()
            context["featured_news"] = featured
            if featured is not None:
                news = news.exclude(pk=featured.pk)
            context["latest_news"] = news[: max(self.news_count - 1, 0)]
        context["news_index"] = NewsIndexPage.objects.live().public().descendant_of(self).first()
        documents = (
            DocumentPage.objects.live()
            .public()
            .filter(locale=self.locale)
            .select_related("category")
            .order_by("-doc_date", "-first_published_at")
        )
        context["latest_documents"] = documents[: self.documents_count] if self.documents_count else []
        context["documents_index"] = DocumentIndexPage.objects.live().public().descendant_of(self).first()
        return context
