"""Библиотека «Видео» в меню админки: загрузка видеофайлов для видеоблога."""

from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from .models import Video


class VideoViewSet(SnippetViewSet):
    model = Video
    icon = "media"
    menu_label = "Видео"
    menu_order = 210
    add_to_admin_menu = True
    copy_view_enabled = False
    list_display = ["title", "orientation", "created_at"]
    list_filter = ["orientation"]
    search_fields = ["title"]
    search_backend_name = None


register_snippet(VideoViewSet)
