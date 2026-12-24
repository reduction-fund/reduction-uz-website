"""Что разрешено хранить браузеру, Nginx и Cloudflare — и что нигде оставаться не должно."""

import time
from pathlib import PurePosixPath
from urllib.parse import urlsplit

import pytest
from django.conf import settings as django_settings
from django.core.files.base import ContentFile
from django.test import Client
from wagtail.documents import get_document_model
from wagtail.images import get_image_model
from wagtail.images.tests.utils import get_test_image_file
from wagtail.models import Collection, CollectionViewRestriction, Page, PageViewRestriction

from core.pagecache import NGINX_STALE

from .nginx_stand import SITE, Stand, require_docker, run

ADMIN = django_settings.ADMIN_URL_PREFIX
PERSONAL, DYNAMIC = {"private", "no-store"}, {"private", "no-cache"}

# developers.cloudflare.com/cache/concepts/default-cache-behavior (сверено 22.12.2026)
CLOUDFLARE_EXTENSIONS = set(
    "7z csv gif midi png tif zip avi doc gz mkv ppt tiff zst avif docx ico mp3 pptx ttf apk dmg iso mp4 ps webm "
    "bin ejs jar ogg rar webp bmp eot jpg otf svg woff bz2 eps jpeg pdf svgz woff2 class exe js pict swf xls css "
    "flac mid pls tar xlsx".split()
)


def cloudflare_stores(url: str, headers) -> bool:
    """Сохранит ли ответ Cloudflare по своим правилам по умолчанию."""
    get = {name.lower(): value for name, value in headers.items()}.get
    rule = get("cloudflare-cdn-cache-control") or get("cdn-cache-control") or get("cache-control") or ""
    directives = {part.strip().lower() for part in rule.split(",")}
    if directives & {"private", "no-store", "no-cache", "max-age=0"} or get("set-cookie"):
        return False
    path = urlsplit(url).path
    return PurePosixPath(path).suffix[1:].lower() in CLOUDFLARE_EXTENSIONS or path == "/robots.txt"


def directives(response) -> set:
    return {part.strip() for part in response.get("Cache-Control", "").split(",")}


def assert_kept_nowhere(client, *paths, status=(200,)):
    for path in paths:
        response = client.get(path)
        assert response.status_code in status, (path, response.status_code)
        assert directives(response) >= PERSONAL and "public" not in directives(response), path
        assert not cloudflare_stores(path, response.headers), path


@pytest.fixture
def media(settings, tmp_path):
    """Файлы на диске, как на сервере: из памяти документы отдаются иначе."""
    settings.MEDIA_ROOT = str(tmp_path)
    disk = {"BACKEND": "django.core.files.storage.FileSystemStorage"}
    settings.STORAGES = {**settings.STORAGES, "default": disk}
    return tmp_path


@pytest.fixture
def documents(db, media):
    """Открытый документ и документ из раздела под паролем."""
    root = Collection.get_first_root_node()
    closed = root.add_child(name="Закрытый раздел")
    CollectionViewRestriction.objects.create(collection=closed, restriction_type="password", password="section-pass")
    made = {}
    for name, collection in (("open", root), ("closed", closed)):
        document = get_document_model()(title=name, collection=collection)
        document.file.save(f"{name}.pdf", ContentFile(b"%PDF-1.4 " + name.encode()))
        document.save()
        made[name] = document
    return made


def enter_password(client, form_response, password):
    action = form_response.content.decode().split('action="')[1].split('"')[0]
    return client.post(action, {"password": password, "return_url": form_response.wsgi_request.path})


def test_rules_of_cloudflare_are_modelled():
    """Без заголовка PDF попал бы в общий кеш — именно от этого защищают тесты ниже."""
    assert cloudflare_stores("/documents/1/x.pdf", {}) and cloudflare_stores("/x.png", {"Cache-Control": "public"})
    assert not cloudflare_stores("/ru/", {}) and not cloudflare_stores("/x.pdf", {"Set-Cookie": "a=1"})
    assert not cloudflare_stores("/x.png", {"Cache-Control": "public", "Cloudflare-CDN-Cache-Control": "no-store"})


def test_documents_are_kept_nowhere(documents, client):
    assert_kept_nowhere(client, documents["open"].url, documents["closed"].url, f"{documents['open'].url}?x=.css")
    assert_kept_nowhere(client, "/documents/999999/none.pdf", status=(404,))


def test_document_behind_password_is_kept_nowhere(documents):
    visitor, stranger = Client(), Client()
    url = documents["closed"].url
    form = visitor.get(url)
    assert b"%PDF" not in form.content
    enter_password(visitor, form, "section-pass")
    opened = visitor.get(url)
    assert opened["Content-Type"] == "application/pdf" and b"%PDF" in b"".join(opened.streaming_content)
    assert directives(opened) == PERSONAL and not cloudflare_stores(url, opened.headers)
    # Ответ «не изменился» запрет тоже повторяет.
    documents["closed"].file_hash = "abc"
    documents["closed"].save()
    unchanged = visitor.get(url, HTTP_IF_NONE_MATCH='"abc"')
    assert unchanged.status_code == 304 and directives(unchanged) == PERSONAL
    assert b"%PDF" not in stranger.get(url).content


def test_page_behind_password_is_kept_nowhere(ru_news):
    PageViewRestriction.objects.create(page=ru_news, restriction_type="password", password="page-pass")
    visitor, url = Client(), ru_news.get_url()
    enter_password(visitor, visitor.get(url), "page-pass")
    opened = visitor.get(url)
    assert "Текст новости" in opened.content.decode() and "X-Cache" not in opened
    assert_kept_nowhere(visitor, url)
    assert_kept_nowhere(Client(), url)


def test_admin_is_kept_nowhere(client, admin_client):
    inside = ("", "pages/", "reports/", "snippets/blog/video/", "api/main/pages/", "jsi18n/", "no-such/x.css", "x.css/")
    assert_kept_nowhere(admin_client, *(ADMIN + path for path in inside), status=(200, 301, 404))
    assert_kept_nowhere(client, f"{ADMIN}login/", "/_util/login/", ADMIN, f"{ADMIN}x.css", status=(200, 301, 302, 404))


def test_staff_view_of_public_page_is_kept_nowhere(admin_client, site_tree, settings):
    settings.PAGE_CACHE_SECONDS = 60
    assert_kept_nowhere(admin_client, "/", "/ru/", "/ru/search/?query=x")


def test_dynamic_answers_are_not_shared(client, site_tree):
    paths = ("/ru/search/?query=x", "/ru/?utm_source=x", "/ru/no-such-page/", "/ru/x.pdf", "/uz/", "/sitemap.xml")
    for path in paths:
        response = client.get(path)
        assert directives(response) == DYNAMIC and not cloudflare_stores(path, response.headers), path
    assert "no-store" in client.get("/healthz/")["Cache-Control"]


def test_same_for_everyone_stays_cacheable(client, site_tree, settings):
    settings.PAGE_CACHE_SECONDS = 60
    from django.core.cache import cache

    cache.clear()
    assert [client.get("/ru/")["Cache-Control"] for _ in range(2)] == [NGINX_STALE] * 2
    for path in ("/robots.txt", "/speculation-rules.json"):
        assert "public" in directives(client.get(path)), path


def test_deleted_files_disappear(documents, media, client, django_capture_on_commit_callbacks):
    document, image = documents["open"], get_image_model()(title="x", file=get_test_image_file())
    image.save()
    files = [media / item.file.name for item in (document, image, image.get_rendition("width-20"))]
    assert all(path.is_file() for path in files)
    url = document.url
    with django_capture_on_commit_callbacks(execute=True):
        document.delete()
        image.delete()
    assert not any(path.exists() for path in files)
    assert client.get(url).status_code == 404


def test_unpublished_page_disappears(client, ru_news, settings, django_capture_on_commit_callbacks):
    settings.PAGE_CACHE_SECONDS = 60
    url = ru_news.get_url()
    assert [client.get(url).status_code for _ in range(2)] == [200, 200]
    with django_capture_on_commit_callbacks(execute=True):
        Page.objects.get(pk=ru_news.pk).specific.unpublish()
    response = client.get(url)
    assert response.status_code == 404 and "X-Cache" not in response and directives(response) == DYNAMIC


# --- То же на живом Nginx: ответы приложения заменяет заглушка ---

APPLICATION = """server {
    listen 8000;
    default_type text/html;
    location = /ru/ {
        if (-f /tmp/unpublished) { return 404 gone; }
        add_header X-Cache HIT;
        add_header Cache-Control "%s";
        return 200 "$request_id";
    }
    location /documents/ {
        default_type application/pdf;
        add_header Cache-Control "private, no-store";
        return 200 "$request_id";
    }
    location / { add_header Cache-Control "private, no-cache"; return 200 "$request_id"; }
}
""".replace("%s", NGINX_STALE)


@pytest.fixture(scope="module")
def nginx(tmp_path_factory):
    require_docker()
    folder = tmp_path_factory.mktemp("cache")
    for name in ("images/a.png", "video/a.mp4", "documents/a.pdf"):
        path = folder / "media" / name
        path.parent.mkdir(parents=True)
        path.write_bytes(b"file")
    with Stand(folder, upstream=APPLICATION, mounts=((folder / "media", "/srv/media"),), limits=False) as stand:
        yield stand


def test_live_nginx_stores_only_public_pages(nginx):
    first, second = nginx.get(f"{SITE}/ru/"), nginx.get(f"{SITE}/ru/")
    assert first.body == second.body and second.headers["x-proxy-cache"] == "HIT"
    # Ни браузеру, ни CDN страница не оставляется, служебный заголовок для Nginx наружу не выходит.
    assert second.headers["cache-control"] == "private, no-cache"
    staff = nginx.get(f"{SITE}/ru/", "-H", "Cookie: __Host-sessionid=x")
    assert staff.body != first.body and staff.headers["x-proxy-cache"] == "BYPASS"
    for path in ("/documents/1/closed.pdf", "/secret/login/", "/ru/search/", "/ru/x.css", "/sitemap.xml"):
        one, two = nginx.get(SITE + path), nginx.get(SITE + path)
        assert one.body != two.body and "private" in two.headers["cache-control"], path
        assert not cloudflare_stores(path, two.headers), path
    assert nginx.get(f"{SITE}/documents/1/closed.pdf").headers["cache-control"] == "private, no-store"


def test_live_nginx_files(nginx):
    image = nginx.get(f"{SITE}/media/images/a.png")
    assert (image.status, image.headers["cache-control"]) == (200, "public, max-age=2592000")
    # Удалённое изображение исчезает с CDN само, без ручной очистки.
    assert image.headers["cloudflare-cdn-cache-control"] == "public, max-age=600"
    video = nginx.get(f"{SITE}/media/video/a.mp4")
    assert video.status == 200 and not cloudflare_stores("/media/video/a.mp4", video.headers)
    part = nginx.get(f"{SITE}/media/video/a.mp4", "-H", "Range: bytes=0-1")
    assert part.status == 206 and "public" in part.headers["cache-control"]
    # Закрытый документ нельзя забрать прямо из папки, а «нет такого файла» не запоминается.
    assert nginx.get(f"{SITE}/media/documents/a.pdf").status == 404
    missing = nginx.get(f"{SITE}/media/images/none.png")
    assert missing.status == 404 and missing.headers["cache-control"] == "private, no-store"
    assert not cloudflare_stores("/media/images/none.png", missing.headers)
    assert missing.headers["x-content-type-options"] == "nosniff"


def test_live_unpublished_page_disappears_under_constant_visits(nginx):
    """Предел — 30 секунд, даже если страницу всё это время открывают."""
    url = f"{SITE}/ru/"
    assert nginx.get(url).status == 200
    run("docker", "exec", nginx.web, "touch", "/tmp/unpublished")  # noqa: S108
    started = time.monotonic()
    while nginx.get(url).status == 200:
        assert time.monotonic() - started < 33, "снятая страница всё ещё открывается"
        time.sleep(0.5)
