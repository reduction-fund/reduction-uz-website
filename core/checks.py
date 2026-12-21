"""Системные проверки проекта (manage.py check --deploy)."""

import os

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


@register(Tags.files, deploy=True)
def upload_dirs_check(app_configs, **kwargs):
    """Загрузка видео и крупных фото падает с ошибкой 500, если приложение не может писать в эти каталоги."""
    from .uploads import writable_dir

    problems = []
    for name in ("MEDIA_ROOT", "FILE_UPLOAD_TEMP_DIR"):
        path = getattr(settings, name, None)
        if path and os.path.isdir(path) and not writable_dir(path):
            problems.append(
                Warning(
                    f"{name} ({path}) недоступен для записи пользователю приложения: "
                    "загрузка файлов больше 2,5 МБ (видео, крупные фото) закончится ошибкой 500.",
                    hint="Сделайте владельцем каталога пользователя приложения (в Docker — app, uid 10001).",
                    id="core.W002",
                )
            )
    return problems
