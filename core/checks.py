"""Системные проверки проекта (manage.py check --deploy)."""

from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def admin_path_check(app_configs, **kwargs):
    if getattr(settings, "ADMIN_PATH", "admin") in {"admin", "cms", "wagtail", "panel"}:
        return [
            Warning(
                f"Админка открывается по очевидному адресу /{settings.ADMIN_PATH}/.",
                hint="Задайте случайный адрес в переменной DJANGO_ADMIN_PATH (например, `openssl rand -hex 12`).",
                id="core.W001",
            )
        ]
    return []
