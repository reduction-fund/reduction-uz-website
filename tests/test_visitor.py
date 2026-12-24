"""Адрес посетителя нельзя подделать, а ограничения запросов — обойти (живой Nginx).

Роли на стенде: посетитель без сертификата (в том числе чужой Worker, обратившийся прямо к серверу),
чужая зона Cloudflare с общим сертификатом Cloudflare или со своим, наша зона со своим сертификатом.
"""

import ipaddress
import re
import shutil
import socket
import ssl
import uuid

import pytest

from .nginx_stand import ROOT, SITE, Authority, Stand, require_docker, require_ipv6

LOGIN = f"{SITE}/secret/login/"
EXAMPLE = ROOT / "deploy/nginx/cloudflare/trust.conf.example"
FORGED = [
    ("CF-Connecting-IP: 8.8.8.8",),
    ("cf-connecting-ip: 8.8.8.8", "CF-Connecting-IP: 9.9.9.9"),
    ("CF_Connecting_IP: 8.8.8.8",),
    ("X-Forwarded-For: 8.8.8.8",),
    ("X-Forwarded-For: 8.8.8.8", "X-Forwarded-For: 9.9.9.9"),
    ("X_Forwarded_For: 8.8.8.8",),
    ("X-Real-IP: 8.8.8.8", "X_Real_IP: 8.8.8.8"),
    ("True-Client-IP: 8.8.8.8", "X-Client-IP: 8.8.8.8"),
    ("Forwarded: for=8.8.8.8;proto=https;host=reduction.uz",),
    ("CF-Connecting-IP: 8.8.8.8", "CF-Ray: 8f0000000000abcd-TAS", "CDN-Loop: cloudflare", "CF-Worker: evil.example"),
]


def headers(*lines) -> list:
    return [option for line in lines for option in ("-H", line)]


def from_visitor(address: str) -> list:
    return headers(f"CF-Connecting-IP: {address}")


def allowed(stand, options) -> int:
    """Сколько попыток входа подряд дошло до приложения; остальные должны получить 429."""
    codes = [stand.get(LOGIN, *each).status for each in options]
    assert set(codes) <= {200, 429}, codes
    return codes.count(200)


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
    require_docker()
    folder = tmp_path_factory.mktemp("certificates")
    ours, cloudflare = Authority(folder, "reduction-zone"), Authority(folder, "origin-pull.cloudflare.net")
    (folder / "same").mkdir()
    namesake = Authority(folder / "same", "reduction-zone")
    return {
        "ca": ours.pem,
        "ours": ours.issue("ours", "reduction.uz"),
        "общий сертификат Cloudflare": cloudflare.issue("shared", "origin-pull.cloudflare.net"),
        "свой центр с теми же именами": namesake.issue("namesake", "reduction.uz"),
        "самоподписанный": ("--cert", str(namesake.pem), "--key", str(folder / "same/reduction-zone.key")),
        "наш, но просроченный": ours.issue("expired", "reduction.uz", "-days", "-1"),
    }


@pytest.fixture
def direct(tmp_path):
    """Как сейчас: Cloudflare не подключён, сертификата зоны нет."""
    require_docker()
    with Stand(tmp_path) as stand:
        yield stand


@pytest.fixture(scope="module")
def zone(certificates, tmp_path_factory):
    """Как после подключения: на сервере лежит сертификат центра нашей зоны и образец настройки."""
    folder = tmp_path_factory.mktemp("zone")
    settings = folder / "cloudflare"
    settings.mkdir()
    shutil.copy(EXAMPLE, settings / "trust.conf")
    shutil.copy(certificates["ca"], settings / "zone-ca.pem")
    with Stand(folder, mounts=((settings, "/etc/nginx/cloudflare"),)) as stand:
        yield stand


def assert_not_forged(stand, *options, **kwargs):
    """До приложения дошёл адрес соединения и ни одного чужого заголовка."""
    seen = stand.get(SITE, *options, **kwargs).seen
    address = seen["x_forwarded_for"]
    assert ipaddress.ip_address(address).is_private and seen["x_real_ip"] == address, seen
    others = ("cf_connecting_ip", "true_client_ip", "forwarded", "x_client_ip")
    assert [seen[name] for name in others] == [""] * 4
    return address


@pytest.mark.parametrize("protocol", ["--http1.1", "--http2"])
def test_headers_are_ignored_before_cloudflare(direct, protocol):
    for forged in FORGED:
        assert_not_forged(direct, protocol, *headers(*forged))


def test_login_limit_holds_before_cloudflare(direct):
    changing = [
        headers(f"CF-Connecting-IP: 9.9.9.{i}", f"X-Forwarded-For: 9.9.9.{i}", f"X-Real-IP: 9.9.9.{i}")
        for i in range(12)
    ]
    assert allowed(direct, changing) == 6


@pytest.mark.parametrize("protocol", ["--http1.1", "--http2"])
def test_headers_without_certificate_are_ignored(zone, protocol):
    """В обход Cloudflare: обычный посетитель или чужой Worker, который знает IP сервера."""
    for forged in FORGED:
        assert_not_forged(zone, protocol, *headers(*forged))


def test_login_limit_holds_without_our_certificate(zone, certificates):
    """Запас один: ни новый адрес в заголовке, ни чужой сертификат его не пополняют."""
    options = ([], certificates["общий сертификат Cloudflare"])
    assert allowed(zone, [[*options[i % 2], *from_visitor(f"9.9.9.{i}")] for i in range(12)]) == 6


@pytest.mark.parametrize(
    "name",
    ["общий сертификат Cloudflare", "свой центр с теми же именами", "самоподписанный", "наш, но просроченный"],
)
def test_other_certificates_give_no_trust(zone, certificates, name):
    """Доверие получает наша зона, а не «кто-то из Cloudflare» и не совпадение имён в сертификате."""
    for protocol in ("--http1.1", "--http2"):
        mark = uuid.uuid4().hex
        reply = zone.get(f"{SITE}/{mark}", protocol, *certificates[name], *from_visitor("8.8.8.8"))
        if reply.status == 400:
            assert not reply.seen
            continue
        assert ipaddress.ip_address(reply.seen["x_forwarded_for"]).is_private and not reply.seen["cf_connecting_ip"]
        assert re.search(rf"/{mark} .+ direct$", zone.logs(), re.M)


def test_wrong_certificate_in_cloudflare_does_not_close_site(zone, certificates):
    """Если в Cloudflare по ошибке включён общий сертификат, посетители этого не заметят."""
    assert zone.get(SITE, *certificates["общий сертификат Cloudflare"], *from_visitor("8.8.8.8")).status == 200


@pytest.mark.parametrize("address", ["198.51.100.7", "2001:db8:1:2:3:4:5:6", "2001:db8::7", "2a06:98c0:3600::103"])
def test_visitor_address_comes_through_our_zone(zone, certificates, address):
    # Посетитель сам прислал X-Forwarded-For — Cloudflare дописывает к нему, а не заменяет.
    extra = headers(f"X-Forwarded-For: 6.6.6.6, {address}", "X-Real-IP: 6.6.6.6", "True-Client-IP: 6.6.6.6")
    seen = zone.get(SITE, *certificates["ours"], *from_visitor(address), *extra).seen
    assert (seen["x_forwarded_for"], seen["x_real_ip"], seen["true_client_ip"]) == (address, address, "")
    assert re.search(rf"^{re.escape(address)} - - \[.+ cloudflare$", zone.logs(), re.M)


@pytest.mark.parametrize(
    "value", [None, "", "unknown", "8.8.8.8, 9.9.9.9", "8.8.8.8:443", "8.8.8.8 x", "deadbeef", "-"]
)
def test_unusable_header_falls_back_to_connection(zone, certificates, value):
    """Значение не бывает пустым: запросы без адреса Nginx бы не ограничивал."""
    options = [] if value is None else headers(f"CF-Connecting-IP: {value}" if value else "CF-Connecting-IP;")
    assert_not_forged(zone, *certificates["ours"], *options)


def test_limits_through_our_zone(zone, certificates):
    ours = certificates["ours"]
    # Один посетитель упирается в ограничение, разные друг другу не мешают.
    assert allowed(zone, [[*ours, *from_visitor("198.51.100.20")]] * 12) == 6
    assert allowed(zone, [[*ours, *from_visitor(f"198.51.100.{i}")] for i in range(30, 42)]) == 12
    # Чужие Workers, идущие через нашу зону, Cloudflare показывает одним адресом: запас у них общий.
    assert allowed(zone, [[*ours, *from_visitor("2a06:98c0:3600::103")]] * 12) == 6


def test_ipv6_visitor_cannot_rotate_addresses(zone, certificates):
    ours = certificates["ours"]
    same = [f"2001:db8:5:6:{i:x}::1" if i % 2 else f"2001:db8:5:6:1:2:3:{i:x}" for i in range(1, 13)]
    assert len({ipaddress.ip_network(f"{address}/64", strict=False) for address in same}) == 1
    assert allowed(zone, [[*ours, *from_visitor(address)] for address in same]) == 6
    # Сеть с нулями записывают двумя способами — запас вырастает самое большее вдвое, а не без конца.
    zeros = [f"2001:db8::{i:x}:2:3:4" if i % 2 else f"2001:db8:0:0:{i:x}::1" for i in range(1, 31)]
    assert len({ipaddress.ip_network(f"{address}/64", strict=False) for address in zeros}) == 1
    assert allowed(zone, [[*ours, *from_visitor(address)] for address in zeros]) <= 12
    # Посетители из разных сетей друг другу не мешают.
    assert allowed(zone, [[*ours, *from_visitor(f"2001:db8:7:{i:x}::1")] for i in range(1, 13)]) == 12


def test_ipv6_straight_to_server(zone):
    require_ipv6()
    for forged in FORGED:
        assert_not_forged(zone, *headers(*forged), ipv6=True)


def test_other_server_name_gives_nothing(zone, certificates):
    """Имя в TLS и имя в запросе не совпадают: проверку сертификата так не миновать."""
    forged = from_visitor("8.8.8.8")
    for name, host in (("www.reduction.uz", "reduction.uz"), ("other.example", "reduction.uz")):
        reply = zone.get(f"https://{name}/", *forged, *headers(f"Host: {host}"), "--http1.1")
        assert reply.status in (301, 421) or reply.seen["x_forwarded_for"] != "8.8.8.8", (name, host)
        reply = zone.get(f"https://{name}/", *certificates["общий сертификат Cloudflare"], *forged)
        assert reply.status in (301, 421) or reply.seen["x_forwarded_for"] != "8.8.8.8", (name, host)


def test_resumed_tls_session_does_not_gain_trust(zone):
    """Сессия TLS, начатая без сертификата, после возобновления доверия не получает."""
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    host, port = zone.address().rsplit(":", 1)
    lines = ["GET / HTTP/1.1", "Host: reduction.uz", "CF-Connecting-IP: 8.8.8.8", "Connection: close"]
    request = "\r\n".join([*lines, "", ""]).encode()
    for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
        context.minimum_version = context.maximum_version = version
        session, reused = None, []
        for _ in range(2):
            raw = socket.create_connection((host, int(port)), timeout=5)
            with context.wrap_socket(raw, server_hostname="reduction.uz", session=session) as connection:
                connection.sendall(request)
                answer = b"".join(iter(lambda: connection.recv(4096), b"")).decode()
                session = connection.session
                reused.append(connection.session_reused)
            assert re.search(r"^x_forwarded_for=(?!8\.8\.8\.8)\d", answer, re.M), answer
        assert reused == [False, True], version


def test_plain_http_never_reaches_application(zone):
    for forged in FORGED:
        reply = zone.get("http://reduction.uz/x/", *headers(*forged), port=80)
        assert (reply.status, reply.headers["location"], reply.seen) == (301, f"{SITE}/x/", {})


def test_every_limit_counts_the_same_visitor():
    text = (ROOT / "deploy/nginx/reduction.conf").read_text()
    keys = re.findall(r"^limit_(?:req|conn)_zone (\S+)", text, re.M)
    assert len(keys) == 4 and set(keys) == {"$visitor_net"}
    everything = "".join(path.read_text() for path in (ROOT / "deploy/nginx").rglob("*.conf*"))
    assert "real_ip_header" not in everything and "set_real_ip_from" not in everything
