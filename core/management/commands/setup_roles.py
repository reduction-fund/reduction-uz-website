"""Создание ролей сотрудников (групп Wagtail) с разграничением прав.

Роли:
  Авторы              — создают материалы и правят свои черновики, отправляют на проверку.
  Переводчики         — правят любые страницы (языковые версии), без публикации.
  Редакторы           — проверяют, правят и публикуют материалы.
  Администраторы      — всё содержимое, рубрики, «Сведения о Фонде», медиатека.
  Антикоррупция       — просмотр обращений из Telegram-бота с персональными данными (без доступа к страницам).
  Суперпользователь   — флаг is_superuser (пользователи, настройки, токен Telegram-бота).

    python manage.py setup_roles
"""

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction
from wagtail.models import (
    Collection,
    GroupApprovalTask,
    GroupCollectionPermission,
    GroupPagePermission,
    Page,
)

PAGE_PERMS = {
    "Авторы": ["add_page"],
    "Переводчики": ["add_page", "change_page"],
    "Редакторы": ["add_page", "change_page", "publish_page", "lock_page", "unlock_page"],
    "Администраторы": ["add_page", "change_page", "publish_page", "bulk_delete_page", "lock_page", "unlock_page"],
}

MEDIA_PERMS = {
    "Авторы": ["add_image", "choose_image", "add_document", "choose_document"],
    "Переводчики": ["add_image", "choose_image", "add_document", "choose_document"],
    "Редакторы": ["add_image", "change_image", "choose_image", "add_document", "change_document", "choose_document"],
    "Администраторы": [
        "add_image",
        "change_image",
        "delete_image",
        "choose_image",
        "add_document",
        "change_document",
        "delete_document",
        "choose_document",
        "add_collection",
        "change_collection",
    ],
}

# Кнопка «Перевести» (создание языковых версий) требует отдельного права.
TRANSLATE = "simple_translation.submit_translation"

# Библиотека «Видео» (видеоблог): загрузка видео — авторам и редакторам, удаление — администраторам.
VIDEO_VIEW = "blog.view_video"
VIDEO_ADD = "blog.add_video"
VIDEO_CHANGE = "blog.change_video"
VIDEO_DELETE = "blog.delete_video"

# Помощник на сайте: ответы, нормативные акты, настройки и статистика
ASSISTANT_PERMS = [
    "assistant.add_answer",
    "assistant.change_answer",
    "assistant.delete_answer",
    "assistant.add_legalsource",
    "assistant.change_legalsource",
    "assistant.change_assistantsettings",
    "assistant.view_assistantcounter",
]

MODEL_PERMS = {
    "Авторы": [VIDEO_VIEW, VIDEO_ADD],
    "Переводчики": [TRANSLATE, VIDEO_VIEW],
    "Редакторы": [
        TRANSLATE,
        VIDEO_VIEW,
        VIDEO_ADD,
        VIDEO_CHANGE,
        "news.add_newscategory",
        "news.change_newscategory",
        "site_documents.add_documentcategory",
        "site_documents.change_documentcategory",
    ],
    "Администраторы": [
        TRANSLATE,
        VIDEO_VIEW,
        VIDEO_ADD,
        VIDEO_CHANGE,
        VIDEO_DELETE,
        "news.add_newscategory",
        "news.change_newscategory",
        "news.delete_newscategory",
        "site_documents.add_documentcategory",
        "site_documents.change_documentcategory",
        "site_documents.delete_documentcategory",
        "core.change_sitesettings",
        *ASSISTANT_PERMS,
    ],
}

# Роль без прав на страницы: просмотр обращений антикоррупционного бота.
ANTICORRUPTION_GROUP = "Антикоррупция"
# view_personal_data — расшифрованные Ф. И. О., телефон и тексты. Для роли «только статистика»
# создайте отдельную группу с одним правом view_appeal (см. docs/TELEGRAM_BOT.md).
ANTICORRUPTION_PERMS = ["antikor.view_appeal", "antikor.view_personal_data"]


class Command(BaseCommand):
    help = "Создаёт группы ролей сотрудников и назначает им права."

    @transaction.atomic
    def handle(self, *args, **options):
        root_page = Page.get_first_root_node()
        root_collection = Collection.get_first_root_node()
        access_admin = Permission.objects.get(content_type__app_label="wagtailadmin", codename="access_admin")

        for name in PAGE_PERMS:
            group, _ = Group.objects.get_or_create(name=name)
            group.permissions.add(access_admin)
            for codename in PAGE_PERMS[name]:
                perm = Permission.objects.get(content_type__app_label="wagtailcore", codename=codename)
                GroupPagePermission.objects.get_or_create(group=group, page=root_page, permission=perm)
            for codename in MEDIA_PERMS[name]:
                perm = Permission.objects.filter(codename=codename).first()
                if perm is not None:
                    GroupCollectionPermission.objects.get_or_create(
                        group=group, collection=root_collection, permission=perm
                    )
            for full in MODEL_PERMS.get(name, []):
                app_label, codename = full.split(".")
                perm = Permission.objects.get(content_type__app_label=app_label, codename=codename)
                group.permissions.add(perm)
            self.stdout.write(f"  роль «{name}»: готова")

        group, _ = Group.objects.get_or_create(name=ANTICORRUPTION_GROUP)
        group.permissions.add(access_admin)
        for full in ANTICORRUPTION_PERMS:
            app_label, codename = full.split(".")
            group.permissions.add(Permission.objects.get(content_type__app_label=app_label, codename=codename))
        self.stdout.write(f"  роль «{ANTICORRUPTION_GROUP}»: готова")

        # Согласование публикаций: задача стандартного процесса Wagtail назначается редакторам.
        editors = Group.objects.get(name="Редакторы")
        admins = Group.objects.get(name="Администраторы")
        for task in GroupApprovalTask.objects.all():
            task.groups.add(editors, admins)

        self.stdout.write(self.style.SUCCESS("Роли настроены."))
