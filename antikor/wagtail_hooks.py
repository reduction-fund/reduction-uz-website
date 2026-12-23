"""Раздел «Обращения (антикоррупция)» в админке: только просмотр (и удаление — у кого есть право).

Ф. И. О., телефон и тексты видят только пользователи с правом «Может видеть персональные
данные заявителей» (antikor.view_personal_data) и суперпользователи; остальным они показаны
скрытыми. Поиск — по номеру обращения и имени пользователя Telegram: зашифрованные поля
в базе искать нельзя.
"""

import re

from django.utils.functional import cached_property
from wagtail import hooks
from wagtail.admin.ui.tables import Column
from wagtail.admin.views.generic import IndexView, InspectView
from wagtail.admin.viewsets.model import ModelViewSet
from wagtail.permission_policies import ModelPermissionPolicy

from .models import Appeal

READ_ONLY_ACTIONS = {"add", "change"}
PERSONAL_FIELDS = {"full_name", "phone", "text"}
PERSONAL_PERMISSION = "antikor.view_personal_data"
HIDDEN = "•••• скрыто"
NUMBER_RE = re.compile(r"^\s*(?:№|n|no\.?|#)?\s*(\d{1,10})\s*$", re.IGNORECASE)


def can_view_personal_data(user) -> bool:
    return bool(user and user.is_active and user.has_perm(PERSONAL_PERMISSION))


class AppealPermissionPolicy(ModelPermissionPolicy):
    """Обращения поступают только через бота: создавать и изменять их в админке нельзя никому."""

    def user_has_permission(self, user, action):
        if action in READ_ONLY_ACTIONS:
            return False
        return super().user_has_permission(user, action)

    def users_with_any_permission(self, actions):
        return super().users_with_any_permission([action for action in actions if action not in READ_ONLY_ACTIONS])


class AppealIndexView(IndexView):
    @cached_property
    def columns(self):
        columns = super().columns
        if can_view_personal_data(self.request.user):
            return columns
        return [
            Column(column.name, label=column.label, accessor=lambda appeal: HIDDEN)
            if column.name in PERSONAL_FIELDS
            else column
            for column in columns
        ]

    def search_queryset(self, queryset):
        """Номер обращения («15», «№15») — точное совпадение; иначе — имя пользователя Telegram."""
        if not self.is_searching:
            return queryset
        query = self.search_query.strip()
        match = NUMBER_RE.match(query)
        if match:
            return queryset.filter(pk=int(match.group(1)))
        return queryset.filter(telegram_username__icontains=query.lstrip("@"))


class AppealInspectView(InspectView):
    def get_field_display_value(self, field_name, field):
        if field_name in PERSONAL_FIELDS and not can_view_personal_data(self.request.user):
            return HIDDEN
        return super().get_field_display_value(field_name, field)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["can_view_personal_data"] = can_view_personal_data(self.request.user)
        context["conversation"] = self.object.messages.select_related("reply_to")
        return context


class AppealViewSet(ModelViewSet):
    model = Appeal
    icon = "warning"
    menu_label = "Обращения (антикор)"
    menu_order = 250
    add_to_admin_menu = True
    index_view_class = AppealIndexView
    inspect_view_class = AppealInspectView
    inspect_view_enabled = True
    copy_view_enabled = False
    form_fields = ["full_name", "phone", "region", "text"]  # формы недоступны: см. AppealPermissionPolicy
    list_display = [
        "__str__",
        "created_at",
        "status",
        "full_name",
        "phone",
        "region_label",
        "district_label",
        Column("telegram_username", label="Telegram", accessor="telegram_label", sort_key="telegram_username"),
        "assigned_reviewer_name",
    ]
    list_filter = ["status", "created_at", "region", "language"]
    search_fields = ["telegram_username"]  # фактический поиск — AppealIndexView.search_queryset
    search_backend_name = None
    inspect_view_fields = [
        "created_at",
        "status",
        "full_name",
        "phone",
        "telegram_label",
        "telegram_user_id",
        "region_label",
        "district_label",
        "language_label",
        "text",
        "assigned_reviewer_name",
        "taken_at",
        "closed_at",
        "closed_by_name",
        "topic_error",
    ]
    inspect_template_name = "antikor/appeal_inspect.html"

    @property
    def permission_policy(self):
        return AppealPermissionPolicy(self.model)


@hooks.register("register_admin_viewset")
def register_appeal_viewset():
    return AppealViewSet("antikor_appeals")
