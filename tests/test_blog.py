"""Видеоблог: загрузка видео, записи, плеер, блок на главной."""

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings
from wagtail.models import Locale

pytestmark = pytest.mark.django_db

MP4_HEAD = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64
WEBM_HEAD = b"\x1a\x45\xdf\xa3" + b"\x00" * 64


def make_video(title="Ролик", orientation="vertical", name="clip.mp4", content=MP4_HEAD):
    from blog.models import Video

    video = Video(title=title, orientation=orientation, file=SimpleUploadedFile(name, content, "video/mp4"))
    video.full_clean()
    video.save()
    return video


def add_post(lang, title, **fields):
    from blog.models import BlogIndexPage, BlogPostPage

    index = BlogIndexPage.objects.get(locale=Locale.objects.get(language_code=lang), slug="blog")
    post = BlogPostPage(title=title, **fields)
    index.add_child(instance=post)
    post.save_revision().publish()
    return post


@pytest.mark.parametrize(
    ("name", "content"),
    [("clip.mp4", MP4_HEAD), ("clip.MOV", MP4_HEAD), ("clip.webm", WEBM_HEAD)],
)
def test_video_upload_accepts_real_formats(site_tree, name, content):
    video = make_video(name=name, content=content)
    assert video.file.name.startswith("video/")


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("clip.exe", MP4_HEAD, "формате MP4"),
        ("clip.mp4", b"<html><script>alert(1)</script></html>", "не похож на видео"),
        ("clip.webm", MP4_HEAD, "не похож на видео"),
    ],
)
def test_video_upload_rejects_bad_files(site_tree, name, content, message):
    with pytest.raises(ValidationError) as exc:
        make_video(name=name, content=content)
    assert message in str(exc.value)


@override_settings(VIDEO_MAX_UPLOAD_MB=0)
def test_video_upload_size_limit(site_tree):
    with pytest.raises(ValidationError) as exc:
        make_video()
    assert "слишком большой" in str(exc.value)


def test_video_file_deleted_with_record(site_tree):
    video = make_video()
    storage, name = video.file.storage, video.file.name
    assert storage.exists(name)
    video.delete()
    assert not storage.exists(name)


def test_post_requires_video_or_link(site_tree):
    from blog.models import BlogPostPage

    with pytest.raises(ValidationError):
        BlogPostPage(title="Пусто", slug="empty").full_clean()


def test_blog_section_exists_in_every_language(site_tree):
    for prefix in ("", "/uz-cyrl", "/ru", "/en"):
        assert Client().get(f"{prefix}/press/blog/").status_code == 200


def test_uploaded_video_post_and_home_shelf(site_tree):
    vertical = make_video("Вертикальное")
    horizontal = make_video("Горизонтальное", orientation="horizontal")
    add_post("ru", "Вертикальный ролик", slug="vertical", video=vertical, intro="Описание ролика")
    add_post("ru", "Горизонтальный ролик", slug="horizontal", video=horizontal)

    html = Client().get("/ru/press/blog/vertical/").content.decode()
    assert 'class="vpost vpost--vertical"' in html
    assert '<video class="vplayer" controls playsinline' in html
    assert f'<source src="{vertical.file.url}" type="video/mp4">' in html
    assert "Описание ролика" in html
    assert 'property="og:type" content="video.other"' in html
    assert "Горизонтальный ролик" in html  # «Другие видео»

    html = Client().get("/ru/press/blog/horizontal/").content.decode()
    assert 'class="vpost"' in html

    home = Client().get("/ru/").content.decode()
    assert 'aria-labelledby="video-title"' in home and "Вертикальный ролик" in home
    assert 'href="/ru/press/blog/"' in home  # «Все видео»
    assert "data-video-preview" in home
    # Записи другого языка на главную не попадают
    assert 'aria-labelledby="video-title"' not in Client().get("/").content.decode()


def test_home_videos_can_be_hidden(site_tree):
    from home.models import HomePage

    add_post("ru", "Ролик", slug="clip", video=make_video())
    home = HomePage.objects.get(locale__language_code="ru")
    home.videos_count = 0
    home.save_revision().publish()
    assert 'aria-labelledby="video-title"' not in Client().get("/ru/").content.decode()


def test_youtube_link_is_embedded_privately(site_tree):
    add_post("en", "YouTube clip", slug="yt", video_url="https://youtu.be/dQw4w9WgXcQ")
    html = Client().get("/en/press/blog/yt/").content.decode()
    assert 'src="https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"' in html
    assert "Watch on YouTube" in html


def test_instagram_link_is_a_button_not_an_embed(site_tree):
    add_post("ru", "Рилс", slug="reels", video_url="https://www.instagram.com/reel/ABC123/")
    html = Client().get("/ru/press/blog/reels/").content.decode()
    assert "instagram.com/embed" not in html and "<iframe" not in html
    assert 'href="https://www.instagram.com/reel/ABC123/" target="_blank"' in html
    assert "Смотреть в Instagram" in html


def test_used_video_cannot_be_deleted(site_tree):
    from django.db.models import ProtectedError

    video = make_video()
    add_post("ru", "Ролик", slug="clip", video=video)
    with pytest.raises(ProtectedError):
        video.delete()


def test_video_admin_upload(site_tree, admin_client):
    from blog.models import Video

    upload = SimpleUploadedFile("reel.mp4", MP4_HEAD, "video/mp4")
    response = admin_client.post(
        "/admin/snippets/blog/video/add/",
        {"title": "Reels", "orientation": "vertical", "file": upload},
    )
    assert response.status_code == 302, response.content.decode()[:500]
    assert Video.objects.get(title="Reels").file.name.endswith(".mp4")


def test_admin_cannot_delete_video_used_in_post(site_tree, admin_client):
    from blog.models import Video

    video = make_video()
    add_post("ru", "Ролик", slug="clip", video=video)
    page = admin_client.get(f"/admin/snippets/blog/video/delete/{video.pk}/")
    assert page.status_code == 200
    response = admin_client.post(f"/admin/snippets/blog/video/delete/{video.pk}/")
    assert response.status_code in (200, 302)
    assert Video.objects.filter(pk=video.pk).exists()


def test_video_description_is_used_when_post_has_none(site_tree):
    video = make_video("С описанием")
    video.description = "Короткое дополнение\nко второй строке"
    video.save()
    add_post("ru", "Без описания", slug="no-intro", video=video)
    add_post("ru", "Со своим описанием", slug="own-intro", video=video, intro="Описание записи")

    html = Client().get("/ru/press/blog/no-intro/").content.decode()
    assert '<p class="article__lead">Короткое дополнение<br>ко второй строке</p>' in html
    assert '<meta name="description" content="Короткое дополнение' in html
    assert '<meta property="og:description" content="Короткое дополнение' in html

    html = Client().get("/ru/press/blog/own-intro/").content.decode()
    assert '<p class="article__lead">Описание записи</p>' in html
    assert "Короткое дополнение" not in html


def test_video_admin_upload_large_file(site_tree, admin_client, settings, tmp_path):
    """Файлы больше FILE_UPLOAD_MAX_MEMORY_SIZE идут через временный каталог (видео 30–50 МБ на сайте)."""
    from blog.models import Video
    from core.uploads import prepare_upload_temp_dir

    settings.MEDIA_ROOT = str(tmp_path / "media")
    settings.FILE_UPLOAD_TEMP_DIR = str(tmp_path / "media" / ".upload-tmp")
    settings.FILE_UPLOAD_MAX_MEMORY_SIZE = 1024
    prepare_upload_temp_dir()

    upload = SimpleUploadedFile("Большой ролик.mp4", MP4_HEAD + b"\x00" * 256 * 1024, "video/mp4")
    response = admin_client.post(
        "/admin/snippets/blog/video/add/",
        {"title": "Большой", "orientation": "vertical", "file": upload, "description": "Пара слов о видео"},
    )
    assert response.status_code == 302, response.content.decode()[:500]
    video = Video.objects.get(title="Большой")
    assert video.description == "Пара слов о видео"
    assert video.file.size == len(MP4_HEAD) + 256 * 1024
    assert list((tmp_path / "media" / ".upload-tmp").iterdir()) == []  # временный файл перенесён


def test_unwritable_upload_temp_dir_is_recreated(settings, tmp_path, monkeypatch):
    """Пустой каталог от root (так он попадал в образ) приложение пересоздаёт от своего имени."""
    from core import uploads

    temp_dir = tmp_path / ".upload-tmp"
    temp_dir.mkdir()
    settings.FILE_UPLOAD_TEMP_DIR = str(temp_dir)
    removed = []
    real_rmdir = uploads.os.rmdir
    monkeypatch.setattr(uploads, "writable_dir", lambda path: bool(removed))
    monkeypatch.setattr(uploads.os, "rmdir", lambda path: (removed.append(path), real_rmdir(path)))

    uploads.prepare_upload_temp_dir()
    assert removed == [str(temp_dir)]
    assert temp_dir.is_dir()

    # Каталог не пустой — его не трогаем, запуск не падает
    removed.clear()
    (temp_dir / "keep").write_text("x")
    monkeypatch.setattr(uploads, "writable_dir", lambda path: False)
    uploads.prepare_upload_temp_dir()
    assert (temp_dir / "keep").exists()


def test_upload_dirs_deploy_check(settings, tmp_path, monkeypatch):
    from core import uploads
    from core.checks import upload_dirs_check

    settings.MEDIA_ROOT = str(tmp_path)
    settings.FILE_UPLOAD_TEMP_DIR = str(tmp_path)
    assert upload_dirs_check(None) == []
    monkeypatch.setattr(uploads, "writable_dir", lambda path: False)
    assert [w.id for w in upload_dirs_check(None)] == ["core.W002", "core.W002"]
