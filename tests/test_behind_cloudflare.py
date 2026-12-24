"""Сервер за Cloudflare: переключатель deploy/scripts/cloudflare.sh на живом Nginx."""

import os
import shutil
import stat
import subprocess

import pytest

from .nginx_stand import ROOT, SITE, Authority, Stand, has_ipv6, require_docker, run

SCRIPT = ROOT / "deploy/scripts/cloudflare.sh"
FOLDER = ROOT / "deploy/nginx/cloudflare"
VISITOR = ("-H", "CF-Connecting-IP: 198.51.100.7")


def test_everything_is_off_in_repository():
    """В проекте только образцы: настройку сервера включает владелец отдельной командой."""
    tracked = run("git", "-C", str(ROOT), "ls-files", "deploy/nginx/cloudflare").splitlines()
    names = {name.removeprefix("deploy/nginx/cloudflare/") for name in tracked}
    assert names == {".gitignore", "trust.conf.example", "lock.conf.example", "http/names.conf.example"}


class Server(Stand):
    def __init__(self, folder):
        self.settings, self.issued = folder / "cloudflare", folder / "issued"
        (self.settings / "http").mkdir(parents=True)
        challenge = folder / "certbot/.well-known/acme-challenge"
        challenge.mkdir(parents=True)
        (challenge / "token").write_text("proof")
        mounts = ((self.settings, "/etc/nginx/cloudflare"), (folder / "certbot", "/var/www/certbot"))
        super().__init__(folder, mounts=mounts, limits=False)

    def switch(self, command: str) -> subprocess.CompletedProcess:
        values = {"NGINX_CONTAINER": self.nginx, "CLOUDFLARE_DIR": self.settings, "CLOUDFLARE_ISSUED_DIR": self.issued}
        env = {**os.environ, **{name: str(value) for name, value in values.items()}}
        return subprocess.run(["bash", str(SCRIPT), command], capture_output=True, text=True, timeout=60, env=env)

    def do(self, command: str) -> str:
        done = self.switch(command)
        assert done.returncode == 0, done.stderr
        return done.stdout

    def refuse(self, command: str) -> str:
        before = self.active()
        done = self.switch(command)
        assert done.returncode == 1 and self.active() == before
        return done.stderr

    def active(self) -> list:
        return sorted(str(path.relative_to(self.settings)) for path in self.settings.rglob("*.conf"))

    @property
    def certificate(self) -> tuple:
        return ("--cert", str(self.issued / "client.pem"), "--key", str(self.issued / "client.key"))

    def visitor(self, *options, **kwargs) -> str:
        """Чей адрес получило приложение; пусто — запрос до него не дошёл."""
        return self.get(SITE, *options, *VISITOR, **kwargs).seen.get("x_forwarded_for", "")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    require_docker()
    with Server(tmp_path_factory.mktemp("server")) as server:
        yield server


@pytest.fixture
def fresh(server):
    server.do("off")
    shutil.rmtree(server.issued, ignore_errors=True)
    (server.settings / "zone-ca.pem").unlink(missing_ok=True)
    return server


@pytest.fixture
def trusted(fresh):
    fresh.do("prepare")
    fresh.do("trust")
    return fresh


def always_works(server) -> None:
    """То, что не должно ломаться ни в одном режиме."""
    assert server.get(SITE + "/secret/", port=8443).seen["x_admin_entrance"] == "1"
    for name in ("reduction.uz", "www.reduction.uz"):
        reply = server.get(f"http://{name}/.well-known/acme-challenge/token", port=80)
        assert (reply.status, reply.body) == (200, "proof"), name
    assert server.get("http://reduction.uz/ru/", port=80).headers["location"] == f"{SITE}/ru/"


def test_off_by_default(fresh):
    assert fresh.active() == []
    status = fresh.do("status")
    assert "не учитывается" in status and "открыт для всех" in status and "не выпущен" in status
    assert fresh.visitor() not in ("", "198.51.100.7")
    always_works(fresh)


def test_certificate_is_the_only_one_of_its_kind(fresh):
    fresh.do("prepare")
    assert stat.S_IMODE(fresh.issued.stat().st_mode) == 0o700
    assert {(path.name, stat.S_IMODE(path.stat().st_mode)) for path in fresh.issued.iterdir()} == {
        ("client.pem", 0o600),
        ("client.key", 0o600),
    }
    text = run("openssl", "x509", "-in", str(fresh.issued / "client.pem"), "-noout", "-text")
    assert "CA:FALSE" in text and "TLS Web Client Authentication" in text
    # Ключа центра не осталось: ещё один такой сертификат выпустить нельзя.
    left = [path for path in fresh.settings.rglob("*") if path.is_file()]
    assert [path.name for path in left] == ["zone-ca.pem"] and "PRIVATE" not in left[0].read_text()
    assert "уже есть" in fresh.refuse("prepare")


def test_does_not_start_without_own_certificate(fresh, tmp_path):
    assert "сначала выполните prepare" in fresh.refuse("trust")
    shutil.copy(Authority(tmp_path, "origin-pull.cloudflare.net").pem, fresh.settings / "zone-ca.pem")
    assert "общий сертификат Cloudflare" in fresh.refuse("trust")


def test_cannot_lock_before_cloudflare_works(tmp_path):
    """Главная ошибка — закрыть сайт раньше, чем заработал Cloudflare. Сценарий её не даст."""
    require_docker()
    with Server(tmp_path) as server:
        server.do("prepare")
        assert "сначала выполните trust" in server.refuse("lock")
        server.do("trust")
        assert server.visitor() != ""
        assert "ни одного посещения" in server.refuse("lock")
        assert server.visitor() != ""


def test_wrong_certificate_in_cloudflare(tmp_path):
    """В Cloudflare включён общий сертификат вместо нашего: сайт открыт, но закрыть обход нельзя."""
    require_docker()
    shared = Authority(tmp_path, "origin-pull.cloudflare.net").issue("shared", "origin-pull.cloudflare.net")
    with Server(tmp_path) as server:
        server.do("prepare")
        server.do("trust")
        assert server.visitor(*shared) not in ("", "198.51.100.7")
        assert "ни одного посещения" in server.refuse("lock")


def test_trust_keeps_site_open(trusted):
    assert trusted.visitor(*trusted.certificate) == "198.51.100.7"
    assert trusted.visitor() not in ("", "198.51.100.7")
    always_works(trusted)


def test_lock_closes_every_way_around(trusted, tmp_path):
    ours = trusted.certificate
    assert trusted.visitor(*ours) == "198.51.100.7"
    output = trusted.do("lock")
    assert "через Cloudflare" in output and "только через нашу зону" in trusted.do("status")
    # Наша зона проходит, админка через SSH и продление сертификата — тоже.
    for protocol in ("--http1.1", "--http2"):
        assert trusted.visitor(protocol, *ours) == "198.51.100.7"
    always_works(trusted)
    for name in ("reduction.uz", "www.reduction.uz"):
        assert trusted.get(f"https://{name}/.well-known/acme-challenge/token", *ours).body == "proof"
    assert trusted.get("https://www.reduction.uz/ru/", *ours).headers["location"] == f"{SITE}/ru/"
    # Напрямую — ничего: ни страниц, ни файлов, ни перенаправления.
    for path in ("/", "/ru/", "/secret/", "/static/x.css", "/media/x.png", "/documents/1/x.pdf", "/healthz/"):
        assert trusted.get(SITE + path).status == 0, path
        assert trusted.get(f"https://www.reduction.uz{path}").status == 0, path
    if has_ipv6():
        assert trusted.get(SITE, ipv6=True).status == 0
    # Чужая зона Cloudflare: общий сертификат и свой.
    for authority in ("origin-pull.cloudflare.net", "reduction.uz origin CA"):
        other = Authority(tmp_path, authority).issue("other", "reduction.uz")
        assert trusted.visitor(*other) == ""
    # По IP и с чужим именем сертификат сайта даже не показывается.
    address = trusted.address()
    for name in ((), ("-servername", "other.example")):
        command = ["openssl", "s_client", "-connect", address, *(name or ("-noservername",))]
        shown = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10)
        assert "BEGIN CERTIFICATE" not in shown.stdout
    # Имя в TLS своё, в запросе — чужое.
    assert trusted.get(SITE, "--http1.1", "-H", "Host: other.example").status == 0


def test_rollback_is_one_command(trusted):
    trusted.visitor(*trusted.certificate)
    trusted.do("lock")
    trusted.do("unlock")
    assert trusted.active() == ["trust.conf"] and trusted.visitor() != ""
    trusted.do("lock")
    trusted.do("off")
    assert trusted.active() == []
    # После off заголовку не верят никому, даже с нашим сертификатом.
    assert trusted.visitor(*trusted.certificate) not in ("", "198.51.100.7")
    always_works(trusted)


def test_broken_configuration_is_not_applied(trusted):
    trusted.visitor(*trusted.certificate)
    broken = trusted.settings / "broken.conf"
    broken.write_text("nonsense;\n")
    try:
        assert "возвращена прежняя" in trusted.refuse("lock")
        assert trusted.visitor() != ""  # сайт продолжает работать на прежней конфигурации
    finally:
        broken.unlink()
