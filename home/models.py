"""Главная страница. Одна на каждую языковую версию сайта."""

from django.db import models
from django.db.models import Q
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.fields import RichTextField, StreamField
from wagtail.models import Page
from wagtail.search import index

from core.blocks import INLINE_FEATURES, BodyBlock, QuickLinkBlock
from pages.models import CONTENT_PAGE_TYPES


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
    quick_links = StreamField(
        [("link", QuickLinkBlock())],
        blank=True,
        verbose_name="Быстрые ссылки",
        help_text="Плитки под главным блоком: услуги, обращения, контакты. Лучше всего 4–8 плиток.",
    )
    news_count = models.PositiveSmallIntegerField("Количество новостей на главной", default=7)
    documents_count = models.PositiveSmallIntegerField("Количество документов на главной", default=5)
    videos_count = models.PositiveSmallIntegerField(
        "Количество видео на главной",
        default=5,
        help_text="Последние записи видеоблога. 0 — не показывать блок.",
    )
    body = StreamField(
        BodyBlock(),
        blank=True,
        verbose_name="Дополнительные блоки",
        help_text="Направления деятельности, полезные ссылки и другие блоки. Порядок меняется перетаскиванием.",
    )

    content_panels = Page.content_panels + [
        MultiFieldPanel([FieldPanel("hero_title"), FieldPanel("hero_text")], heading="Главный блок"),
        FieldPanel("quick_links"),
        FieldPanel("announcement"),
        MultiFieldPanel(
            [FieldPanel("news_count"), FieldPanel("videos_count"), FieldPanel("documents_count")], heading="Ленты"
        ),
        FieldPanel("body"),
    ]
    search_fields = Page.search_fields + [index.SearchField("hero_text"), index.SearchField("body")]

    parent_page_types = ["wagtailcore.Page"]
    subpage_types = ["pages.SectionPage", *CONTENT_PAGE_TYPES]

    class Meta:
        verbose_name = "Главная страница"

    def get_context(self, request, *args, **kwargs):
        from documents.models import DocumentIndexPage, DocumentPage
        from news.models import NewsIndexPage, NewsPage
        from pages.models import SectionPage

        context = super().get_context(request, *args, **kwargs)
        news = NewsPage.objects.live().public().filter(locale=self.locale).select_related("cover").order_by("-date")
        if self.news_count:
            featured = news.filter(is_featured=True).first() or news.first()
            context["featured_news"] = featured
            if featured is not None:
                news = news.exclude(pk=featured.pk)
            context["latest_news"] = news[: max(self.news_count - 1, 0)]
        indexes = NewsIndexPage.objects.live().public().descendant_of(self)
        context["news_index"] = indexes.filter(slug="news").first() or indexes.first()

        from blog.models import BlogIndexPage, BlogPostPage

        if self.videos_count:
            context["latest_videos"] = (
                BlogPostPage.objects.live()
                .public()
                .filter(locale=self.locale)
                .select_related("video", "video__poster", "cover")
                .order_by("-date")[: self.videos_count]
            )
            context["blog_index"] = BlogIndexPage.objects.live().public().descendant_of(self).first()

        document_indexes = DocumentIndexPage.objects.live().public().descendant_of(self)
        home_sources = Q(pk__in=[])
        for index_page in document_indexes.filter(show_on_home=True):
            home_sources |= DocumentPage.objects.child_of_q(index_page)
        documents = (
            DocumentPage.objects.live()
            .public()
            .filter(home_sources)
            .select_related("category")
            .order_by("-doc_date", "-first_published_at")
        )
        context["latest_documents"] = documents[: self.documents_count] if self.documents_count else []
        documents_section = SectionPage.objects.live().public().child_of(self).filter(slug="documents").first()
        context["documents_index"] = documents_section or document_indexes.first()
        return context
