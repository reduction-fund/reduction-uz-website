"""Раздел «Обращения (антикоррупция)» в админке: только просмотр (и удаление — у кого есть право)."""

from wagtail import hooks
from wagtail.admin.viewsets.model import ModelViewSet
from wagtail.permission_policies import ModelPermissionPolicy

from .models import Appeal

READ_ONLY_ACTIONS = {"add", "change"}


class AppealPermissionPolicy(ModelPermissionPolicy):
    """Обращения поступают только через бота: создавать и изменять их в админке нельзя никому."""

    def user_has_permission(self, user, action):
        if action in READ_ONLY_ACTIONS:
            return False
        return super().user_has_permission(user, action)

    def users_with_any_permission(self, actions):
        return super().users_with_any_permission([action for action in actions if action not in READ_ONLY_ACTIONS])


class AppealViewSet(ModelViewSet):
    model = Appeal
    icon = "warning"
    menu_label = "Обращения (антикор)"
    menu_order = 250
    add_to_admin_menu = True
    inspect_view_enabled = True
    copy_view_enabled = False
    form_fields = ["full_name", "phone", "region", "text"]  # формы недоступны: см. AppealPermissionPolicy
    list_display = ["__str__", "created_at", "full_name", "phone", "region_label", "telegram_username"]
    list_filter = ["region", "language"]
    search_fields = ["full_name", "phone", "text", "telegram_username"]
    search_backend_name = None
    inspect_view_fields = [
        "created_at",
        "full_name",
        "phone",
        "telegram_username",
        "telegram_user_id",
        "region_label",
        "language_label",
        "text",
    ]
    inspect_template_name = "antikor/appeal_inspect.html"

    @property
    def permission_policy(self):
        return AppealPermissionPolicy(self.model)


@hooks.register("register_admin_viewset")
def register_appeal_viewset():
    return AppealViewSet("antikor_appeals")
