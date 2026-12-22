"""Закрытый вход в админку: core.entrance и порт 8443 в Nginx."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model

ROOT = Path(__file__).resolve().parent.parent
ADMIN = django_settings.ADMIN_URL_PREFIX
TUNNEL = {"HTTP_X_ADMIN_ENTRANCE": "1"}
STAFF_PATHS = [ADMIN, f"{ADMIN}login/", f"{ADMIN}pages/", "/_util/login/", "/ru/_util/login/", "/uz-cyrl/_util/login/"]


@pytest.fixture
def closed(settings):
    settings.ADMIN_TUNNEL_ONLY = True


def _headers(response):
    return {k: v for k, v in response.items() if k not in ("Content-Length", "Set-Cookie")}


@pytest.mark.django_db
def test_open_by_default(client):
    assert client.get(f"{ADMIN}login/").status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("path", STAFF_PATHS)
def test_closed_from_internet_looks_like_missing_page(closed, client, path):
    response = client.get(path, HTTP_ACCEPT_LANGUAGE="ru")
    missing = client.get("/no-such-page-here/", HTTP_ACCEPT_LANGUAGE="ru")
    assert response.status_code == missing.status_code == 404
    assert _headers(response) == _headers(missing)
    assert response.content == missing.content.replace(b"no-such-page-here", b"_closed")
    assert ADMIN.strip("/").encode() not in response.content.replace(b"administrat", b"")


@pytest.mark.django_db
@pytest.mark.parametrize("value", ["", "0", "true", "1, 1"])
def test_other_header_values_do_not_open(closed, client, value):
    assert client.get(f"{ADMIN}login/", HTTP_X_ADMIN_ENTRANCE=value).status_code == 404


@pytest.mark.django_db
def test_password_is_not_checked_from_internet(closed, client):
    get_user_model().objects.create_superuser("boss", "boss@example.com", "correct-horse-battery")
    data = {"username": "boss", "password": "correct-horse-battery"}
    for path in (f"{ADMIN}login/", "/_util/login/"):
        assert client.post(path, data).status_code == 404
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_session_does_not_work_from_internet(closed, client, admin_user):
    client.force_login(admin_user)
    assert client.get(ADMIN).status_code == 404
    assert client.get(ADMIN, **TUNNEL).status_code in (200, 302)


@pytest.mark.django_db
def test_login_works_through_tunnel(closed, client):
    get_user_model().objects.create_superuser("boss", "boss@example.com", "correct-horse-battery")
    assert client.get(f"{ADMIN}login/", **TUNNEL).status_code == 200
    data = {"username": "boss", "password": "correct-horse-battery"}
    assert client.post(f"{ADMIN}login/", data, **TUNNEL).status_code == 302
    assert "_auth_user_id" in client.session


@pytest.mark.django_db
def test_public_site_stays_open(closed, client):
    for path in ("/healthz/", "/robots.txt", "/sitemap.xml", "/search/", "/ru/search/"):
        assert client.get(path).status_code == 200, path


def test_nginx_decides_who_came_through_tunnel():
    conf = (ROOT / "deploy/nginx/reduction.conf").read_text()
    assert re.search(r'map \$server_port \$admin_entrance \{\s*8443\s+1;\s*default "";\s*\}', conf)
    proxy = (ROOT / "deploy/nginx/snippets/proxy.conf").read_text()
    assert "proxy_set_header X-Admin-Entrance $admin_entrance;" in proxy
    # Каждая передача в приложение идёт с этими заголовками.
    assert conf.count("proxy_pass ") == conf.count("include /etc/nginx/snippets/proxy.conf;")


def test_tunnel_port_is_not_published_to_internet():
    ports = re.findall(r'- "([\d.:]*8443[\d:]*)"', (ROOT / "docker-compose.yml").read_text())
    assert ports == ["127.0.0.1:8443:8443"]
