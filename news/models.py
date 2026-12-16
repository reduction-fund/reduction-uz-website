"""Новости и пресс-служба."""

from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import models
from django.utils import timezone
from modelcluster.fields import ParentalManyToManyField
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page
from wagtail.search import index
from wagtail.snippets.models import register_snippet

from core.blocks import BodyBlock
from core.models import MultilingualNameMixin
from pages.models import CONTAINER_PAGE_TYPES, SectionMenuMixin

NEWS_PER_PAGE = 12


@register_snippet
class NewsCategory(MultilingualNameMixin, models.Model):
    """Рубрика новостей. Одна запись на все языки, название — на каждом языке."""

    slug = models.SlugField("Адрес (латиница)", max_length=80, unique=True)
    sort_order = models.PositiveSmallIntegerField("Порядок", default=0)

    panels = MultilingualNameMixin.name_panels + [FieldPanel("slug"), FieldPanel("sort_order")]

    class Meta:
        ordering = ["sort_order", "name_uz_latn"]
        verbose_name = "Рубрика новостей"
        verbose_name_plural = "Рубрики новостей"

    def __str__(self) -> str:
        return self.name_uz_latn


def paginate(request, queryset, per_page=NEWS_PER_PAGE):
    paginator = Paginator(queryset, per_page)
    number = request.GET.get("page")
    try:
        return paginator.page(number)
    except PageNotAnInteger:
        return paginator.page(1)
    except EmptyPage:
        return paginator.page(paginator.num_pages)


class NewsIndexPage(SectionMenuMixin, Page):
    """Лента: «Новости», «Заявления и выступления», «Заседания», «Пресс-релизы» и т.п."""

    intro = models.TextField("Краткое описание", blank=True, max_length=600)

    content_panels = Page.content_panels + [FieldPanel("intro")]
    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = ["news.NewsPage"]

    class Meta:
        verbose_name = "Лента новостей"
        verbose_name_plural = "Ленты новостей"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        items = (
            NewsPage.objects.live()
            .public()
            .child_of(self)
            .select_related("cover")
            .prefetch_related("categories")
            .order_by("-date")
        )
        category = None
        slug = request.GET.get("category")
        if slug:
            category = NewsCategory.objects.filter(slug=slug).first()
            if category is not None:
                items = items.filter(categories=category)
        context["news_page"] = paginate(request, items)
        context["categories"] = NewsCategory.objects.filter(
            newspage__in=NewsPage.objects.live().child_of(self)
        ).distinct()
        context["active_category"] = category
        return context


class NewsPage(Page):
    date = models.DateTimeField("Дата публикации", default=timezone.now, db_index=True)
    cover = models.ForeignKey(
        "wagtailimages.Image",
        verbose_name="Обложка",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    cover_alt = models.CharField(
        "Описание обложки (alt)",
        max_length=250,
        blank=True,
        help_text="Что изображено — для незрячих посетителей, на языке этой страницы. "
        "Если снимок лишь иллюстрирует новость и ничего не сообщает, оставьте пустым.",
    )
    intro = models.TextField(
        "Краткое содержание",
        max_length=500,
        help_text="1–3 предложения. Показывается в ленте и в поисковых системах.",
    )
    body = StreamField(BodyBlock(), verbose_name="Текст новости")
    categories = ParentalManyToManyField(NewsCategory, verbose_name="Рубрики", blank=True)
    is_featured = models.BooleanField(
        "Главная новость",
        default=False,
        help_text="Самая свежая из отмеченных новостей выводится крупно на главной странице.",
    )

    content_panels = Page.content_panels + [
        MultiFieldPanel([FieldPanel("date"), FieldPanel("is_featured")], heading="Публикация"),
        MultiFieldPanel([FieldPanel("cover"), FieldPanel("cover_alt")], heading="Обложка"),
        FieldPanel("intro"),
        FieldPanel("body"),
        FieldPanel("categories"),
    ]
    search_fields = Page.search_fields + [
        index.SearchField("intro"),
        index.SearchField("body"),
        index.FilterField("date"),
    ]

    parent_page_types = ["news.NewsIndexPage"]
    subpage_types = []

    og_type = "article"

    class Meta:
        verbose_name = "Новость"
        verbose_name_plural = "Новости"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["related_news"] = (
            NewsPage.objects.live()
            .public()
            .sibling_of(self, inclusive=False)
            .select_related("cover")
            .order_by("-date")[:3]
        )
        return context


class EventIndexPage(SectionMenuMixin, Page):
    """Календарь событий: предстоящие и прошедшие мероприятия."""

    intro = models.TextField("Краткое описание", blank=True, max_length=600)

    content_panels = Page.content_panels + [FieldPanel("intro")]
    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = ["news.EventPage"]

    class Meta:
        verbose_name = "Календарь событий"
        verbose_name_plural = "Календари событий"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        events = EventPage.objects.live().public().child_of(self)
        now = timezone.now()
        upcoming = models.Q(start__gte=now) | models.Q(end__gte=now)
        context["upcoming_events"] = events.filter(upcoming).order_by("start")
        context["past_events"] = paginate(request, events.exclude(upcoming).order_by("-start"), per_page=20)
        return context


class EventPage(Page):
    start = models.DateTimeField("Начало", db_index=True)
    end = models.DateTimeField("Окончание", null=True, blank=True)
    location = models.CharField("Место проведения", max_length=300, blank=True)
    intro = models.TextField("Краткое описание", max_length=500)
    body = StreamField(BodyBlock(), blank=True, verbose_name="Подробности")

    content_panels = Page.content_panels + [
        MultiFieldPanel([FieldPanel("start"), FieldPanel("end"), FieldPanel("location")], heading="Когда и где"),
        FieldPanel("intro"),
        FieldPanel("body"),
    ]
    search_fields = Page.search_fields + [index.SearchField("intro"), index.SearchField("body")]

    parent_page_types = ["news.EventIndexPage"]
    subpage_types = []

    class Meta:
        verbose_name = "Событие"
        verbose_name_plural = "События"

    def clean(self):
        super().clean()
        from django.core.exceptions import ValidationError

        if self.start and self.end and self.end < self.start:
            raise ValidationError({"end": "Окончание не может быть раньше начала."})
