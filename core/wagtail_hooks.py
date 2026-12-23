"""Админка: понятный отказ при удалении файлов, которые стоят на сайте (см. core/published_files.py)."""

from django.shortcuts import redirect
from django.urls import path
from wagtail import hooks
from wagtail.admin import messages
from wagtail.documents.views.documents import DeleteView as DocumentDeleteView
from wagtail.images.views.images import DeleteView as ImageDeleteView

from .published_files import MOVE_FORBIDDEN, PROTECTED_MODELS, can_publish, delete_problem, is_locked


class KeepPublishedMixin:
    """Объясняет, где стоит файл, вместо общего «нет прав». Сам запрет — в сигнале pre_delete."""

    edit_url_name = None

    def get(self, request, *args, **kwargs):
        return self.refuse(request) or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self.refuse(request) or super().post(request, *args, **kwargs)

    def refuse(self, request):
        problem = delete_problem(self.object)
        if not problem:
            return None
        messages.error(request, problem)
        return redirect(self.edit_url_name, self.object.pk)


class KeepPublishedImage(KeepPublishedMixin, ImageDeleteView):
    edit_url_name = "wagtailimages:edit"


class KeepPublishedDocument(KeepPublishedMixin, DocumentDeleteView):
    edit_url_name = "wagtaildocs:edit"


# order=-1: раньше адресов самого Wagtail
@hooks.register("register_admin_urls", order=-1)
def published_file_urls():
    return [
        path("images/<int:image_id>/delete/", KeepPublishedImage.as_view()),
        path("documents/delete/<int:document_id>/", KeepPublishedDocument.as_view()),
    ]


@hooks.register("before_bulk_action")
def keep_published_files(request, action_type, objects, action):
    if not objects or objects[0]._meta.label not in PROTECTED_MODELS:
        return None
    problems = []
    if action_type == "delete":
        problems = [problem for obj in objects if (problem := delete_problem(obj))]
    elif action_type == "add_to_collection" and not can_publish(request.user):
        problems = [MOVE_FORBIDDEN.format(title=obj) for obj in objects if is_locked(obj)]
    if not problems:
        return None
    for problem in problems[:5]:
        messages.error(request, problem)
    messages.error(request, "Ни один файл не удалён." if action_type == "delete" else "Ничего не изменено.")
    return redirect(action.next_url)
