"""Опубликованный файл нельзя подменить или незаметно убрать (core/published_files.py)."""

import json
from datetime import timedelta
from io import StringIO
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import Group, User
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import transaction
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone
from wagtail.documents.models import Document
from wagtail.images.models import Image
from wagtail.images.tests.utils import get_test_image_file
from wagtail.models import Collection, ModelLogEntry

from blog.models import BlogIndexPage, BlogPostPage, Video
from core.models import PublishedFile
from core.published_files import PublishedFileError, file_digest, is_locked
from documents.models import DocumentIndexPage, DocumentPage

pytestmark = pytest.mark.django_db

PDF_1, PDF_2 = b"%PDF-1.4 first", b"%PDF-1.4 second"
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


@pytest.fixture(autouse=True)
def file_storage(tmp_path, settings):
    """Настоящие файлы на диске: проверяем и то, что происходит со старым файлом."""
    settings.MEDIA_ROOT = str(tmp_path)
    settings.STORAGES = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"}}


@pytest.fixture
def admin(site_tree):
    user = User.objects.create_superuser("admin", password="x")
    client = Client()
    client.force_login(user)
    client.user = user
    return client


def staff(role):
    call_command("setup_roles", verbosity=0)
    user = User.objects.create_user(role, password="x")
    user.groups.add(Group.objects.get(name=role))
    client = Client()
    client.force_login(user)
    client.user = user
    return client


def make_document(user=None, content=PDF_1, name="akt.pdf"):
    return Document.objects.create(title="Акт", file=ContentFile(content, name=name), uploaded_by_user=user)


def make_image(user=None):
    return Image.objects.create(title="Фото", file=get_test_image_file(size=(30, 20)), uploaded_by_user=user)


def publish_document(document, title="Страница акта"):
    index = DocumentIndexPage.objects.live().filter(locale__language_code="ru").first()
    page = index.add_child(instance=DocumentPage(title=title, slug=f"akt-{document.pk}", file=document, live=False))
    page.save_revision().publish()
    page.refresh_from_db()
    return page


def publish_video(video):
    index = BlogIndexPage.objects.live().filter(locale__language_code="ru").first()
    page = index.add_child(instance=BlogPostPage(title="Запись", slug=f"zapis-{video.pk}", video=video, live=False))
    page.save_revision().publish()
    page.refresh_from_db()
    return page


def document_post(title="Акт", content=PDF_2):
    data = {"title": title, "tags": "", "collection": Collection.get_first_root_node().pk}
    if content is not None:
        data["file"] = SimpleUploadedFile("podmena.pdf", content, content_type="application/pdf")
    return data


def image_post():
    file = get_test_image_file(size=(99, 98)).file.getvalue()
    return {
        "title": "Фото",
        "file": SimpleUploadedFile("podmena.png", file, content_type="image/png"),
        "tags": "",
        "description": "",
        "collection": Collection.get_first_root_node().pk,
    }


def read(obj):
    obj.refresh_from_db()
    with obj.file.storage.open(obj.file.name, "rb") as stream:
        return stream.read()


# ---------------------------------------------------------------- замена файла


def test_publishing_registers_files(admin):
    document = make_document()
    assert not is_locked(document) and not PublishedFile.objects.exists()
    publish_document(document)
    record = PublishedFile.objects.get()
    assert (record.object_id, record.name, record.size) == (document.pk, document.file.name, len(PDF_1))
    assert record.sha256 == file_digest(document)
    assert is_locked(document)


def test_unpublished_file_can_still_be_replaced_and_deleted(admin):
    document = make_document()
    index = DocumentIndexPage.objects.live().filter(locale__language_code="ru").first()
    index.add_child(instance=DocumentPage(title="Черновик", slug="draft", file=document, live=False))
    admin.post(reverse("wagtaildocs:edit", args=[document.pk]), document_post())
    assert read(document) == PDF_2
    admin.post(reverse("wagtaildocs:delete", args=[document.pk]))
    assert not Document.objects.filter(pk=document.pk).exists()


@pytest.mark.parametrize("role", ["superuser", "Авторы", "Переводчики", "Редакторы", "Администраторы"])
def test_published_document_cannot_be_replaced_by_anyone(admin, role):
    client = admin if role == "superuser" else staff(role)
    document = make_document(client.user)
    publish_document(document)
    before = document.file.name
    client.post(reverse("wagtaildocs:edit", args=[document.pk]), document_post(title="Новое название"))
    assert read(document) == PDF_1 and document.file.name == before
    # название видят посетители: его правит только тот, кто вправе публиковать
    assert document.title == ("Акт" if role in ("Авторы", "Переводчики") else "Новое название")


@pytest.mark.parametrize("role", ["superuser", "Авторы", "Редакторы"])
def test_published_image_cannot_be_replaced_by_anyone(admin, role):
    client = admin if role == "superuser" else staff(role)
    video = Video.objects.create(title="Видео", file=ContentFile(MP4, name="a.mp4"))
    image = make_image(client.user)
    page = publish_video(video)
    page.cover = image
    page.save_revision().publish()
    client.post(reverse("wagtailimages:edit", args=[image.pk]), image_post())
    image.refresh_from_db()
    assert (image.width, image.height) == (30, 20) and image.file.storage.exists(image.file.name)


def test_published_video_cannot_be_replaced(admin):
    video = Video.objects.create(title="Видео", file=ContentFile(MP4, name="a.mp4"))
    publish_video(video)
    url = reverse("wagtailsnippets_blog_video:edit", args=[video.pk])
    new = SimpleUploadedFile("b.mp4", MP4 + b"new", content_type="video/mp4")
    data = {"title": "Видео 2", "file": new, "orientation": "vertical", "poster": "", "description": "Текст"}
    admin.post(url, data)
    assert read(video) == MP4
    assert (video.title, video.description) == ("Видео 2", "Текст")


def test_video_poster_is_protected_through_the_video(admin):
    image = make_image()
    video = Video.objects.create(title="Видео", file=ContentFile(MP4, name="a.mp4"), poster=image)
    assert not is_locked(image)  # видео ещё не на сайте
    publish_video(video)
    assert is_locked(image)
    assert set(PublishedFile.objects.values_list("content_type__model", flat=True)) == {"image", "video"}


def test_file_stays_locked_after_page_is_unpublished(admin):
    """Снять страницу, подменить файл и опубликовать снова — тоже подмена."""
    document = make_document()
    page = publish_document(document)
    page.unpublish()
    assert not DocumentPage.objects.get(pk=page.pk).live
    admin.post(reverse("wagtaildocs:edit", args=[document.pk]), document_post())
    assert read(document) == PDF_1


def submit(page, user):
    workflow = page.get_workflow()
    return workflow.start(page, user)


@pytest.mark.parametrize("stage", ["moderation", "scheduled", "scheduled-live"])
def test_file_is_locked_while_page_waits_for_publication(admin, stage):
    """Проверили один файл, а вышел другой — такого быть не должно."""
    document = make_document()
    if stage == "scheduled-live":  # страница уже на сайте, новая редакция выйдет по расписанию
        page = publish_document(make_document(content=b"%PDF-1.4 old"))
        page.file = document
    else:
        index = DocumentIndexPage.objects.live().filter(locale__language_code="ru").first()
        page = index.add_child(instance=DocumentPage(title="Проверка", slug="wait", file=document, live=False))
    if stage == "moderation":
        page.save_revision()
        state = submit(page, admin.user)
    else:
        page.go_live_at = timezone.now() + timedelta(days=1)
        page.save_revision().publish()
    assert not PublishedFile.objects.filter(object_id=document.pk).exists()
    admin.post(reverse("wagtaildocs:edit", args=[document.pk]), document_post())
    assert read(document) == PDF_1
    admin.post(reverse("wagtaildocs:delete", args=[document.pk]))
    assert Document.objects.filter(pk=document.pk).exists()
    if stage == "moderation":  # после отмены согласования файл снова можно исправить
        state.cancel(user=admin.user)
        admin.post(reverse("wagtaildocs:edit", args=[document.pk]), document_post())
        assert read(document) == PDF_2


def test_scheduled_publication_registers_files(admin):
    document = make_document()
    index = DocumentIndexPage.objects.live().filter(locale__language_code="ru").first()
    page = index.add_child(instance=DocumentPage(title="Позже", slug="later", file=document, live=False))
    page.go_live_at = timezone.now() + timedelta(days=1)
    page.save_revision().publish()
    page.revisions.update(approved_go_live_at=timezone.now() - timedelta(minutes=1))
    revision = page.revisions.get()
    revision.content["go_live_at"] = (timezone.now() - timedelta(minutes=1)).isoformat()
    revision.save()
    call_command("publish_scheduled", verbosity=0)
    page.refresh_from_db()
    assert page.live and PublishedFile.objects.get().object_id == document.pk


def test_new_version_is_a_new_file_and_old_page_version_can_be_restored(admin):
    old, new = make_document(), make_document(content=PDF_2)
    page = publish_document(old)
    first = page.latest_revision
    page.file = new
    page.save_revision().publish()
    page.refresh_from_db()
    assert page.file == new and read(old) == PDF_1
    first.publish()
    page.refresh_from_db()
    assert page.file == old


def test_file_stays_locked_when_page_expires_and_returns(admin):
    document = make_document()
    page = publish_document(document)
    DocumentPage.objects.filter(pk=page.pk).update(expire_at=timezone.now() - timedelta(minutes=1))
    call_command("publish_scheduled", verbosity=0)
    page.refresh_from_db()
    assert not page.live
    admin.post(reverse("wagtaildocs:edit", args=[document.pk]), document_post())
    page.expire_at = None
    page.save_revision().publish()  # повторная публикация: тот же файл, вторая запись не нужна
    page.refresh_from_db()
    assert page.live and page.file == document and read(document) == PDF_1
    assert PublishedFile.objects.count() == 1


@pytest.mark.parametrize("place", ["link", "block"])
def test_document_inside_page_text_is_protected(admin, place):
    """Документ стоит не в поле «Файл», а в тексте: ссылкой или блоком «Документы»."""
    document = make_document()
    index = DocumentIndexPage.objects.live().filter(locale__language_code="ru").first()
    page = DocumentPage(title="Текст", slug="tekst", live=False)
    if place == "link":
        block = {"type": "paragraph", "value": f'<p><a linktype="document" id="{document.pk}">Акт</a></p>'}
    else:
        block = {"type": "documents", "value": {"documents": [{"document": document.pk}]}}
    page.body = json.dumps([block])
    index.add_child(instance=page)
    page.save_revision().publish()
    assert PublishedFile.objects.get().object_id == document.pk
    admin.post(reverse("wagtaildocs:edit", args=[document.pk]), document_post())
    assert read(document) == PDF_1


def test_author_cannot_rename_or_move_own_published_file(admin):
    """Название и коллекция видны посетителям, поэтому и окно загрузки, и действия списком закрыты."""
    author = staff("Авторы")
    document = make_document(author.user)
    publish_document(document)
    root = Collection.get_first_root_node()
    other = root.add_child(name="Другая")
    prefix = f"doc-{document.pk}"
    author.post(
        reverse("wagtaildocs:edit_multiple", args=[document.pk]),
        {f"{prefix}-title": "Подмена", f"{prefix}-tags": "", f"{prefix}-collection": other.pk},
        headers={"x-requested-with": "XMLHttpRequest"},
    )
    url = reverse("wagtail_bulk_action", args=["wagtaildocs", "document", "add_to_collection"])
    back = reverse("wagtaildocs:index")
    response = author.post(f"{url}?id={document.pk}&next={back}", {"collection": other.pk}, follow=True)
    assert "Ничего не изменено" in response.content.decode()
    document.refresh_from_db()
    assert (document.title, document.collection) == ("Акт", root)
    admin.post(f"{url}?id={document.pk}&next={back}", {"collection": other.pk})
    document.refresh_from_db()
    assert document.collection == other


def test_form_explains_how_to_publish_a_new_version(admin):
    document = make_document()
    publish_document(document)
    html = admin.get(reverse("wagtaildocs:edit", args=[document.pk])).content.decode()
    field = BeautifulSoup(html, "html.parser").select_one("input[type=file][name=file]")
    assert field.has_attr("disabled")
    assert "Загрузите новую редакцию как новый файл" in html


@pytest.mark.parametrize("change", ["upload", "path", "same-number"])
def test_model_refuses_replacement_in_code(admin, change):
    document = make_document()
    publish_document(document)
    other = make_document(content=PDF_2)
    if change == "same-number":
        document = Document(pk=document.pk, title="Акт", collection=document.collection)
    document.file = other.file.name if change == "path" else ContentFile(PDF_2, name="x.pdf")
    with pytest.raises(PublishedFileError):
        document.save()
    assert read(Document.objects.get(pk=document.pk)) == PDF_1


def test_upload_with_the_same_name_does_not_overwrite(admin):
    document = make_document()
    publish_document(document)
    second = make_document(content=PDF_2, name="akt.pdf")
    assert second.file.name != document.file.name and read(document) == PDF_1


# ---------------------------------------------------------------- удаление


def test_file_on_site_cannot_be_deleted(admin):
    document = make_document()
    publish_document(document)
    url = reverse("wagtaildocs:delete", args=[document.pk])
    for response in (admin.get(url, follow=True), admin.post(url, follow=True)):
        assert "нельзя удалить: файл стоит на сайте или ждёт публикации («Страница акта»)" in response.content.decode()
    assert read(document) == PDF_1
    assert not ModelLogEntry.objects.filter(action="wagtail.delete").exists()


def test_image_on_site_cannot_be_deleted(admin):
    image = make_image()
    page = publish_video(Video.objects.create(title="Видео", file=ContentFile(MP4, name="a.mp4")))
    page.cover = image
    page.save_revision().publish()
    response = admin.post(reverse("wagtailimages:delete", args=[image.pk]), follow=True)
    assert "нельзя удалить" in response.content.decode() and Image.objects.filter(pk=image.pk).exists()
    url = reverse("wagtailimages:delete_multiple", args=[image.pk])
    with transaction.atomic():
        ajax = admin.post(url, headers={"x-requested-with": "XMLHttpRequest"})
    assert ajax.status_code == 403 and Image.objects.filter(pk=image.pk).exists()


def test_author_cannot_delete_own_file_that_was_published(admin):
    author = staff("Авторы")
    document = make_document(author.user)
    page = publish_document(document)
    page.unpublish()
    url = reverse("wagtaildocs:delete", args=[document.pk])
    assert "с правом публикации" in author.post(url, follow=True).content.decode()
    assert Document.objects.filter(pk=document.pk).exists()
    admin.post(url)
    assert not Document.objects.filter(pk=document.pk).exists()


def test_bulk_delete_keeps_everything_if_one_file_is_on_site(admin):
    published, free = make_document(), make_document(content=PDF_2)
    publish_document(published)
    url = reverse("wagtail_bulk_action", args=["wagtaildocs", "document", "delete"])
    back = reverse("wagtaildocs:index")
    response = admin.post(f"{url}?id={published.pk}&id={free.pk}&next={back}", follow=True)
    html = response.content.decode()
    assert "нельзя удалить" in html and "Ни один файл не удалён" in html
    assert Document.objects.count() == 2
    admin.post(f"{url}?id={free.pk}&next={back}")
    assert list(Document.objects.all()) == [published]


def test_file_can_be_deleted_after_removal_from_the_page(admin, django_capture_on_commit_callbacks):
    """Ошибочно опубликованный файл (например, с персональными данными) можно убрать совсем."""
    document = make_document()
    page = publish_document(document)
    page.file = None
    page.save_revision().publish()
    path = document.file.path
    with django_capture_on_commit_callbacks(execute=True):
        admin.post(reverse("wagtaildocs:delete", args=[document.pk]))
    assert not Document.objects.filter(pk=document.pk).exists()
    record = PublishedFile.objects.get()
    assert record.deleted_at and record.sha256  # что было опубликовано, остаётся известно
    assert not Path(path).exists()


# ---------------------------------------------------------------- сверка


def check(*args):
    out, err = StringIO(), StringIO()
    call_command("check_published_files", *args, stdout=out, stderr=err)
    return out.getvalue()


def test_check_registers_old_files_and_passes(admin):
    document = make_document()
    publish_document(document)
    make_document(content=PDF_2)  # нигде не используется — в реестр не попадает
    PublishedFile.objects.all().delete()  # файл опубликован до появления реестра
    assert "реестр опубликованных файлов: 1." in check("--register-only")
    assert "без изменений: 1." in check()
    assert "реестр опубликованных файлов: 0." in check("--register-only")


@pytest.mark.parametrize("damage", ["content", "missing", "database"])
def test_check_finds_changes_made_outside_the_cms(admin, damage):
    document = make_document()
    publish_document(document)
    if damage == "content":
        with open(document.file.path, "wb") as stream:
            stream.write(PDF_2)
    elif damage == "missing":
        document.file.storage.delete(document.file.name)
    else:
        Document.objects.filter(pk=document.pk).update(file=make_document(content=PDF_2).file.name)
    with pytest.raises(CommandError, match="1 из 1"):
        check()


def test_check_registers_files_of_pages_unpublished_earlier(admin):
    document = make_document()
    publish_document(document).unpublish()
    PublishedFile.objects.all().delete()  # страница снята с публикации до появления реестра
    assert not is_locked(document)
    check("--register-only")
    assert is_locked(document)


def test_check_reports_published_file_that_is_missing(admin):
    document = make_document()
    publish_document(document)
    PublishedFile.objects.all().delete()
    document.file.storage.delete(document.file.name)
    check("--register-only")  # запуску сайта не мешает
    with pytest.raises(CommandError, match="1 из 1"):
        check()


def test_repeated_import_leaves_published_files_unchanged(admin):
    call_command("import_govuz", verbosity=0, stdout=StringIO())
    before = {(i.pk, i.file.name): file_digest(i) for i in Image.objects.all()}
    assert before and PublishedFile.objects.exists()
    call_command("import_govuz", verbosity=0, stdout=StringIO())
    after = {(i.pk, i.file.name): file_digest(i) for i in Image.objects.all()}
    assert before.items() <= after.items()
    assert "без изменений" in check()


def test_unreadable_file_does_not_block_publishing(admin):
    document = make_document()
    document.file.storage.delete(document.file.name)
    page = publish_document(document)
    page.refresh_from_db()
    assert page.live and not PublishedFile.objects.exists()
    assert is_locked(document)


@override_settings(PAGE_CACHE_SECONDS=0)
def test_public_document_is_served_unchanged(admin):
    document = make_document()
    publish_document(document)
    admin.post(reverse("wagtaildocs:edit", args=[document.pk]), document_post())
    response = Client().get(document.url)
    assert b"".join(response.streaming_content if response.streaming else [response.content]) == PDF_1
