"""Закрытый вход в админку: core.entrance и порт 8443 в Nginx."""

import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model

from .nginx_stand import SITE, Stand, require_docker, require_ipv6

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
    word = "login" if "_util" in path else ADMIN.strip("/")
    other = "nosuch"[: len(word)].ljust(len(word), "e")
    response = client.get(path, HTTP_ACCEPT_LANGUAGE="ru")
    missing = client.get(path.replace(word, other, 1), HTTP_ACCEPT_LANGUAGE="ru")
    assert response.status_code == missing.status_code == 404
    assert _headers(response) == _headers(missing)
    assert response["Content-Length"] == str(len(response.content))
    assert response.content == missing.content.replace(other.encode(), word.encode())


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


# --- Обход закрытого входа ---


@pytest.mark.django_db
@pytest.mark.parametrize(
    "template",
    ["/{p}", "//{p}/", "/ru/{p}/", "/{p}/login", "/{p}//login/", "/{P}/", "/{p};x/", "/./{p}/", "/x/../{p}/"],
)
def test_address_tricks_do_not_open_or_reveal(closed, client, template):
    """Ни одна запись адреса не открывает админку и не отличается от такой же записи случайного слова."""
    name = ADMIN.strip("/")

    def ask(word):
        response = client.get("/", PATH_INFO=template.format(p=word, P=word.upper()), HTTP_ACCEPT_LANGUAGE="ru")
        location = response.get("Location", "").replace(word, "").replace(word.upper(), "")
        return response.status_code, location, _headers(response).keys()

    assert ask(name) == ask("nosuch")
    assert ask(name)[0] in (301, 404)


@pytest.mark.django_db
def test_percent_encoded_address_stays_closed(closed, client):
    encoded = "/" + "".join(f"%{ord(char):02x}" for char in ADMIN.strip("/")) + "/login/"
    assert client.get(encoded).status_code == 404
    assert client.get(encoded, **TUNNEL).status_code == 200


@pytest.mark.django_db
def test_second_factor_is_still_required_through_tunnel(closed, client, settings):
    """SSH — дополнительное условие, а не замена паролю и коду из приложения."""
    settings.WAGTAIL_2FA_REQUIRED = True
    assert client.get(ADMIN, **TUNNEL).status_code == 302
    get_user_model().objects.create_superuser("boss", "boss@example.com", "correct-horse-battery")
    data = {"username": "boss", "password": "correct-horse-battery"}
    assert client.post(f"{ADMIN}login/", data, **TUNNEL).status_code == 302
    for path in (ADMIN, f"{ADMIN}pages/", f"{ADMIN}users/"):
        response = client.get(path, **TUNNEL)
        assert response.status_code == 302 and "/2fa/" in response["Location"], path


@pytest.fixture(scope="module")
def nginx(tmp_path_factory):
    require_docker()
    with Stand(tmp_path_factory.mktemp("nginx"), limits=False) as stand:
        yield stand


# По одному адресу на каждый location, который передаёт запросы приложению.
PROXIED = ["/", "/secret/login/", "/secret/snippets/blog/video/add/", "/static/x"]
FORGED = [
    ("X-Admin-Entrance: 1",),
    ("x-admin-entrance: 1", "X-Admin-Entrance: 1"),
    ("X_Admin_Entrance: 1",),
    ("X-Admin_Entrance: 1",),
    ("X-Admin-Entrance: 1", "Host: reduction.uz:8443"),
    ("X-Admin-Entrance: 1", "X-Forwarded-Port: 8443", "X-Forwarded-For: 127.0.0.1"),
    ("X-Admin-Entrance: 1", "Connection: X-Admin-Entrance"),
]


@pytest.mark.parametrize("protocol", ["--http1.1", "--http2"])
@pytest.mark.parametrize("headers", FORGED, ids=lambda headers: headers[0] + f" +{len(headers) - 1}")
def test_live_nginx_removes_forged_entrance_header(nginx, protocol, headers):
    options = [option for header in headers for option in ("-H", header)]
    for path in PROXIED:
        reply = nginx.get(SITE + path, protocol, *options)
        assert (reply.status, reply.seen["x_admin_entrance"]) == (200, ""), path


def test_live_nginx_marks_only_tunnel_port(nginx):
    for path in PROXIED:
        assert nginx.get(SITE + path, port=8443).seen["x_admin_entrance"] == "1", path
        assert nginx.get(SITE + path, "-H", "X-Admin-Entrance: 0", port=8443).seen["x_admin_entrance"] == "1", path


def test_live_nginx_ipv6_visitor_is_not_owner(nginx):
    require_ipv6()
    assert nginx.get(SITE + "/secret/", "-H", "X-Admin-Entrance: 1", ipv6=True).seen["x_admin_entrance"] == ""
