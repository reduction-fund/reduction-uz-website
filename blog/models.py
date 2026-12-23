"""Видеоблог: библиотека видео и записи блога с видео (вертикальные и горизонтальные)."""

import re
from urllib.parse import urlparse

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from wagtail.admin.panels import FieldPanel, HelpPanel, MultiFieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page
from wagtail.search import index

from core.blocks import BodyBlock
from core.published_files import VideoForm
from news.models import paginate
from pages.models import CONTAINER_PAGE_TYPES, SectionMenuMixin

from .validators import validate_video_file

POSTS_PER_PAGE = 12

YOUTUBE_ID_RE = re.compile(
    r"(?:youtube(?:-nocookie)?\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
SOCIAL_HOSTS = {
    "instagram.com": "Instagram",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
    "t.me": "Telegram",
    "facebook.com": "Facebook",
    "fb.watch": "Facebook",
}


def video_upload_to(instance, filename):
    return timezone.now().strftime("video/%Y/%m/") + filename


class Video(models.Model):
    """Видеофайл, загруженный на сайт. Один файл можно показать в записях на всех языках."""

    VERTICAL = "vertical"
    HORIZONTAL = "horizontal"
    ORIENTATION_CHOICES = [
        (VERTICAL, "Вертикальное (9:16, как Reels)"),
        (HORIZONTAL, "Горизонтальное (16:9)"),
    ]

    title = models.CharField(
        "Название",
        max_length=255,
        help_text="Для поиска в библиотеке видео. Посетители видят заголовок записи блога.",
    )
    file = models.FileField(
        "Видеофайл",
        upload_to=video_upload_to,
        max_length=255,
        validators=[validate_video_file],
        help_text="MP4 (H.264 + AAC) — открывается во всех браузерах. Также MOV и WebM.",
    )
    poster = models.ForeignKey(
        "wagtailimages.Image",
        verbose_name="Обложка",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Кадр до запуска видео. Если не выбрать, будет показан первый кадр.",
    )
    orientation = models.CharField("Формат", max_length=12, choices=ORIENTATION_CHOICES, default=VERTICAL)
    description = models.TextField(
        "Описание",
        max_length=1000,
        blank=True,
        help_text="Необязательно. Небольшое дополнение текстом: показывается под видео в записях "
        "видеоблога, где своё описание не заполнено.",
    )
    created_at = models.DateTimeField("Загружено", auto_now_add=True)

    panels = [
        HelpPanel(
            content="<p>Видео появится на сайте, когда вы создадите запись в разделе «Видеоблог» "
            "и выберете в ней это видео.</p>"
        ),
        FieldPanel("title"),
        FieldPanel("file"),
        FieldPanel("orientation"),
        FieldPanel("poster"),
        FieldPanel("description"),
    ]

    base_form_class = VideoForm  # опубликованный файл не заменяется

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Видео"
        verbose_name_plural = "Видео"

    def __str__(self) -> str:
        return self.title

    @property
    def is_vertical(self) -> bool:
        return self.orientation == self.VERTICAL

    @property
    def mime_type(self) -> str:
        # MOV с H.264 браузеры воспроизводят как MP4.
        return "video/webm" if self.file.name.lower().endswith(".webm") else "video/mp4"


class BlogIndexPage(SectionMenuMixin, Page):
    """Лента видеоблога."""

    intro = models.TextField("Краткое описание", blank=True, max_length=600)

    content_panels = Page.content_panels + [FieldPanel("intro")]
    parent_page_types = CONTAINER_PAGE_TYPES
    subpage_types = ["blog.BlogPostPage"]

    class Meta:
        verbose_name = "Видеоблог"
        verbose_name_plural = "Видеоблоги"

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        posts = (
            BlogPostPage.objects.live()
            .public()
            .child_of(self)
            .select_related("video", "video__poster", "cover")
            .order_by("-date")
        )
        context["posts_page"] = paginate(request, posts, per_page=POSTS_PER_PAGE)
        return context


class BlogPostPage(Page):
    """Запись блога: видео (загруженное или ссылка), описание и текст."""

    date = models.DateTimeField("Дата публикации", default=timezone.now, db_index=True)
    video = models.ForeignKey(
        Video,
        verbose_name="Видео с сайта",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="posts",
        help_text="Выберите видео из библиотеки «Видео» или загрузите новое там же.",
    )
    video_url = models.URLField(
        "Ссылка на публикацию в соцсети",
        blank=True,
        help_text="Instagram (Reels, пост), YouTube, Telegram или Facebook. Видео с YouTube "
        "встраивается в страницу, если не выбрано видео с сайта; для остальных показывается кнопка.",
    )
    cover = models.ForeignKey(
        "wagtailimages.Image",
        verbose_name="Обложка записи",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Необязательно. По умолчанию — обложка видео.",
    )
    intro = models.TextField(
        "Описание",
        max_length=1000,
        blank=True,
        help_text="1–3 предложения: показываются под видео и в поисковых системах. "
        "Если не заполнено — используется описание видео из библиотеки.",
    )
    body = StreamField(BodyBlock(), blank=True, verbose_name="Текст")

    content_panels = Page.content_panels + [
        FieldPanel("date"),
        MultiFieldPanel([FieldPanel("video"), FieldPanel("video_url"), FieldPanel("cover")], heading="Видео"),
        FieldPanel("intro"),
        FieldPanel("body"),
    ]
    search_fields = Page.search_fields + [
        index.SearchField("intro"),
        index.SearchField("body"),
        index.FilterField("date"),
    ]
    parent_page_types = ["blog.BlogIndexPage"]
    subpage_types = []
    og_type = "video.other"

    class Meta:
        verbose_name = "Запись видеоблога"
        verbose_name_plural = "Записи видеоблога"

    def clean(self):
        super().clean()
        if not self.video_id and not self.video_url:
            raise ValidationError({"video": "Выберите видео с сайта или укажите ссылку на публикацию в соцсети."})

    @property
    def poster(self):
        return self.cover or (self.video.poster if self.video_id else None)

    @property
    def lead(self) -> str:
        """Текст под видео: описание записи, а если его нет — описание видео из библиотеки."""
        return self.intro or (self.video.description if self.video_id else "")

    @property
    def is_vertical(self) -> bool:
        if self.video_id:
            return self.video.is_vertical
        return "/shorts/" in self.video_url or "instagram.com" in self.video_url

    @property
    def youtube_id(self) -> str:
        match = YOUTUBE_ID_RE.search(self.video_url or "")
        return match.group(1) if match else ""

    @property
    def social_network(self) -> str:
        host = (urlparse(self.video_url).hostname or "").lower().removeprefix("www.").removeprefix("m.")
        return SOCIAL_HOSTS.get(host, "")

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["more_posts"] = (
            BlogPostPage.objects.live()
            .public()
            .sibling_of(self, inclusive=False)
            .select_related("video", "video__poster", "cover")
            .order_by("-date")[:4]
        )
        return context
