"""Раздел «Помощник» в админке: ответы, нормативные акты, настройки и статистика."""

from django.core.exceptions import PermissionDenied
from django.urls import path, reverse
from django.views.generic import TemplateView
from wagtail import hooks
from wagtail.admin.menu import MenuItem
from wagtail.admin.ui.tables import BooleanColumn
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet, SnippetViewSetGroup

from . import stats
from .models import Answer, AssistantSettings, LegalSource

STATS_PERMISSION = "assistant.view_assistantcounter"
SETTINGS_PERMISSION = "assistant.change_assistantsettings"


class AnswerViewSet(SnippetViewSet):
    model = Answer
    icon = "help"
    menu_label = "Ответы"
    list_display = ["__str__", BooleanColumn("live", label="Показывать"), "points", "sort_order"]
    list_filter = ["live", "on_home", "source"]
    list_per_page = 100
    ordering = ["sort_order", "key"]
    search_fields = ["label_ru", "label_uz_latn", "label_uz_cyrl", "label_en", "questions_ru", "questions_uz_latn"]
    search_backend_name = None
    copy_view_enabled = False


class LegalSourceViewSet(SnippetViewSet):
    model = LegalSource
    icon = "doc-full"
    menu_label = "Нормативные акты"
    list_display = ["__str__", "edition_date", "checked_at"]
    search_backend_name = None
    copy_view_enabled = False


class PermissionMenuItem(MenuItem):
    """Пункт меню, который виден только при наличии права."""

    def __init__(self, *args, permission: str, **kwargs):
        self.permission = permission
        super().__init__(*args, **kwargs)

    def is_shown(self, request):
        return request.user.has_perm(self.permission)


class AssistantGroup(SnippetViewSetGroup):
    menu_label = "Помощник"
    menu_name = "assistant"
    menu_icon = "help"
    menu_order = 220
    items = (AnswerViewSet, LegalSourceViewSet)

    def get_submenu_items(self):
        options = reverse("wagtailsettings:edit", args=(AssistantSettings._meta.app_label, "assistantsettings"))
        return [
            *super().get_submenu_items(),
            PermissionMenuItem(
                "Статистика", reverse("assistant_stats"), icon_name="history", order=900, permission=STATS_PERMISSION
            ),
            PermissionMenuItem("Настройки", options, icon_name="cog", order=910, permission=SETTINGS_PERMISSION),
        ]


register_snippet(AssistantGroup)


class StatsView(TemplateView):
    template_name = "assistant/stats.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.has_perm(STATS_PERMISSION):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        days = self.request.GET.get("days", "")
        days = int(days) if days in {str(period) for period in stats.PERIODS} else 30
        return super().get_context_data(
            header_title="Статистика помощника",
            page_title="Статистика помощника",
            header_icon="help",
            periods=stats.PERIODS,
            stats=stats.collect(days),
            **kwargs,
        )


@hooks.register("register_admin_urls")
def stats_url():
    return [path("assistant/stats/", StatsView.as_view(), name="assistant_stats")]
