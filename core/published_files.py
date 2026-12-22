"""Опубликованные файлы не подменяются.

Изображение, документ или видео, которые попали на опубликованную страницу, заносятся в реестр
(PublishedFile) с контрольной суммой. После этого (а также пока страница согласуется или ждёт
публикации по расписанию — чтобы вышло именно то, что проверили):

- содержимое файла заменить нельзя никому, в том числе администратору: новая редакция загружается
  как новый файл и выбирается на странице — так замена видна в истории страницы, и прежнюю версию
  можно вернуть;
- удалить файл нельзя, пока он стоит на сайте;
- название, описание и коллекцию меняет только тот, у кого есть право публиковать страницы;
- команда check_published_files находит файлы, изменённые в обход CMS (прямо на диске или в базе).
"""

import hashlib
import logging

from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.db.models.signals import post_delete, pre_delete, pre_save
from django.utils import timezone
from wagtail.admin.forms import WagtailAdminModelForm
from wagtail.contrib.settings.models import BaseGenericSetting, BaseSiteSetting
from wagtail.log_actions import get_active_log_context
from wagtail.models import Page, ReferenceIndex, Revision, TaskState
from wagtail.permission_policies.pages import PagePermissionPolicy
from wagtail.signals import page_published

logger = logging.getLogger(__name__)

PROTECTED_MODELS = ("wagtailimages.Image", "wagtaildocs.Document", "blog.Video")

REPLACE_BLOCKED = (
    "Файл опубликован или согласуется, поэтому заменить его нельзя. Загрузите новую редакцию как новый файл "
    "и выберите её на странице: прежняя версия останется в истории страницы."
)
DELETE_BLOCKED = (
    "«{title}» нельзя удалить: файл стоит на сайте или ждёт публикации ({places}). Сначала уберите его оттуда."
)
DELETE_FORBIDDEN = "«{title}» был опубликован: удалить его может только сотрудник с правом публикации."
MOVE_FORBIDDEN = "«{title}» опубликован: сменить его коллекцию может только сотрудник с правом публикации."
# Поля файла, которые видят посетители (название документа, подпись изображения, доступ к коллекции)
PUBLIC_FIELDS = ("title", "description", "collection")


class PublishedFileError(PermissionDenied):
    """Попытка заменить опубликованный файл или удалить файл, который стоит на сайте."""


def protected_models() -> tuple:
    return tuple(apps.get_model(label) for label in PROTECTED_MODELS)


# ---------------------------------------------------------------- где используется файл


def _load(content_type_id: int, object_id):
    model = ContentType.objects.get_for_id(content_type_id).model_class()
    return model._base_manager.filter(pk=object_id).first() if model else None


def published_places(obj, ever: bool = False, _seen: set | None = None) -> list:
    """Опубликованные страницы и настройки сайта, где виден объект, — прямо или через другой объект
    (например, обложка видео, которое стоит на странице).

    ever=True — также страницы, которые были опубликованы раньше, а сейчас сняты с публикации.
    """
    seen = _seen if _seen is not None else set()
    places = []
    sources = ReferenceIndex.get_references_to(obj).values_list("base_content_type_id", "object_id").distinct()
    for key in sources:
        if key in seen:
            continue
        seen.add(key)
        source = _load(*key)
        if isinstance(source, Page):
            if source.live or (ever and source.first_published_at):
                places.append(source)
        elif isinstance(source, (BaseGenericSetting, BaseSiteSetting)):
            places.append(source)
        elif source is not None:
            places.extend(published_places(source, ever, seen))
    return places


def awaiting_pages(obj) -> list:
    """Страницы с этим файлом, которые согласуются или уже одобрены к публикации по расписанию.

    Черновик хранится в версии страницы, а индекс ссылок Wagtail знает только саму страницу,
    поэтому ссылки читаются из версии.
    """
    revisions = Revision.page_revisions.filter(
        Q(approved_go_live_at__isnull=False) | Q(task_states__status=TaskState.STATUS_IN_PROGRESS)
    ).distinct()
    key = (ContentType.objects.get_for_model(obj).pk, str(obj.pk))
    pages = []
    for revision in revisions:
        page = revision.as_object()
        for content_type_id, object_id, *_path in ReferenceIndex._extract_references_from_object(page):
            target = (content_type_id, str(object_id))
            if target == key or _leads_to(target, obj):
                pages.append(page)
                break
    return pages


def _leads_to(target: tuple, obj) -> bool:
    """Ссылка ведёт на файл через другой объект (обложка видео)."""
    source = _load(*target)
    return source is not None and not isinstance(source, Page) and obj in files_of(source)


def used_on(obj) -> list:
    return published_places(obj) or awaiting_pages(obj)


def files_of(obj, _seen: set | None = None):
    """Файлы, на которые ссылается объект, — прямо или через другие объекты (кроме страниц)."""
    seen = _seen if _seen is not None else set()
    targets = ReferenceIndex.get_references_for_object(obj).values_list("to_content_type_id", "to_object_id")
    for key in targets.distinct():
        if key in seen:
            continue
        seen.add(key)
        target = _load(*key)
        if target is None or isinstance(target, Page):
            continue
        if isinstance(target, protected_models()):
            yield target
        yield from files_of(target, seen)


# ---------------------------------------------------------------- реестр


def file_digest(obj) -> str:
    digest = hashlib.sha256()
    with obj.file.storage.open(obj.file.name, "rb") as stream:
        for chunk in stream.chunks():
            digest.update(chunk)
    return digest.hexdigest()


def registered(obj):
    from .models import PublishedFile

    return PublishedFile.objects.filter(
        content_type=ContentType.objects.get_for_model(obj), object_id=obj.pk, deleted_at=None
    )


def register(obj) -> bool:
    """Заносит файл в реестр. Недоступный файл не должен мешать публикации страницы."""
    from .models import PublishedFile

    if not obj.file or registered(obj).exists():
        return False
    try:
        digest, size = file_digest(obj), obj.file.size
    except OSError:
        logger.warning("Файл опубликован, но не читается: %s №%s", obj._meta.label, obj.pk)
        return False
    _record, created = PublishedFile.objects.get_or_create(
        content_type=ContentType.objects.get_for_model(obj),
        object_id=obj.pk,
        defaults={"name": obj.file.name, "sha256": digest, "size": size},
    )
    return created


def register_page(page) -> int:
    """Заносит в реестр все файлы опубликованной страницы."""
    ReferenceIndex.create_or_update_for_object(page)
    return sum(register(obj) for obj in files_of(page))


def register_all() -> tuple[int, list]:
    """Заносит в реестр файлы опубликованных страниц (быстро: по индексу ссылок Wagtail).

    Возвращает число добавленных и список файлов, которые должны быть на сайте, но не читаются.
    """
    created, unreadable = 0, []
    for model in protected_models():
        content_type = ContentType.objects.get_for_model(model)
        ids = ReferenceIndex.objects.filter(to_content_type=content_type).values_list("to_object_id", flat=True)
        for obj in model._base_manager.filter(pk__in={int(pk) for pk in ids}):
            if registered(obj).exists() or not published_places(obj, ever=True):
                continue
            if register(obj):
                created += 1
            else:
                unreadable.append(obj)
    return created, unreadable


def is_locked(obj) -> bool:
    return bool(obj.pk) and (registered(obj).exists() or bool(used_on(obj)))


def can_publish(user) -> bool:
    return PagePermissionPolicy().user_has_permission(user, "publish")


def delete_problem(obj) -> str:
    """Почему объект нельзя удалить (пустая строка — можно)."""
    places = used_on(obj)
    if not places:
        user = get_active_log_context().user  # кто работает в админке; в командах сервера — None
        if user is not None and registered(obj).exists() and not can_publish(user):
            return DELETE_FORBIDDEN.format(title=obj)
        return ""
    names = ", ".join(f"«{place}»" for place in places[:3])
    if len(places) > 3:
        names += f" и ещё {len(places) - 3}"
    return DELETE_BLOCKED.format(title=obj, places=names)


# ---------------------------------------------------------------- формы админки


class PublishedFileFormMixin:
    """Поле файла опубликованного объекта отключено: присланный в обход формы файл не учитывается."""

    def __init__(self, *args, **kwargs):
        user = kwargs.get("user") or kwargs.get("for_user")
        super().__init__(*args, **kwargs)
        if not is_locked(self.instance):
            return
        if "file" in self.fields:  # в окне загрузки нескольких файлов этого поля нет
            self.fields["file"].disabled = True
            self.fields["file"].help_text = REPLACE_BLOCKED
        if user is not None and not can_publish(user):
            for name in PUBLIC_FIELDS:
                if name in self.fields:
                    self.fields[name].disabled = True


# Формы изображений и документов — в core/media_forms.py: их основа доступна только после загрузки моделей.
class VideoForm(PublishedFileFormMixin, WagtailAdminModelForm):
    pass


# ---------------------------------------------------------------- последний рубеж: сами модели


def _forbid_replacement(sender, instance, raw=False, update_fields=None, **kwargs) -> None:
    # Не instance._state.adding: объект, созданный в коде с номером существующей записи, перезаписал бы её.
    if raw or not instance.pk or (update_fields is not None and "file" not in update_fields):
        return
    old = sender._base_manager.filter(pk=instance.pk).values_list("file", flat=True).first()
    unchanged = instance.file.name == old and getattr(instance.file, "_committed", True)
    if old and not unchanged and is_locked(instance):
        raise PublishedFileError(REPLACE_BLOCKED)


def _forbid_deletion(sender, instance, **kwargs) -> None:
    if problem := delete_problem(instance):
        raise PublishedFileError(problem)


def _mark_deleted(sender, instance, **kwargs) -> None:
    registered(instance).update(deleted_at=timezone.now())


def _on_page_published(sender, instance, **kwargs) -> None:
    register_page(instance)


def connect_signals() -> None:
    for model in protected_models():
        label = model._meta.label_lower
        pre_save.connect(_forbid_replacement, sender=model, dispatch_uid=f"published-file-save-{label}")
        pre_delete.connect(_forbid_deletion, sender=model, dispatch_uid=f"published-file-delete-{label}")
        post_delete.connect(_mark_deleted, sender=model, dispatch_uid=f"published-file-deleted-{label}")
    page_published.connect(_on_page_published, dispatch_uid="published-file-register")
