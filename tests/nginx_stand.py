"""Живая проверка Nginx: настоящий образ с конфигурацией проекта в Docker.

Читать текст конфигурации мало: пройдёт ли обход, зависит от того, как Nginx её выполняет. Вместо
приложения за Nginx стоит заглушка: она возвращает заголовки, которые до неё дошли.
В CI Docker обязателен; на компьютере без Docker такие тесты пропускаются.
"""

import os
import re
import shutil
import socket
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
IMAGE = "nginx:1.30-alpine"
SITE = "https://reduction.uz"

# Заголовки, по которым приложение могло бы судить о посетителе.
WATCHED = (
    "host",
    "x_forwarded_for",
    "x_real_ip",
    "x_forwarded_proto",
    "x_admin_entrance",
    "cf_connecting_ip",
    "true_client_ip",
    "forwarded",
    "x_client_ip",
)
# underscores_in_headers: заглушка заметит и X_Real_IP, если Nginx такое пропустит.
SEEN = "".join(f"{name}=$http_{name}\\n" for name in WATCHED)
ECHO = f"""server {{
    listen 8000;
    underscores_in_headers on;
    default_type text/plain;
    location / {{ return 200 "{SEEN}"; }}
}}
"""


def run(*args, check=True) -> str:
    done = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if check and done.returncode:
        raise RuntimeError(f"{' '.join(args[:3])}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip()


def require_docker() -> None:
    available = shutil.which("docker") and subprocess.run(["docker", "info"], capture_output=True).returncode == 0
    if not available:
        if os.environ.get("CI"):
            pytest.fail("В CI нужен Docker: без него защита не проверяется")
        pytest.skip("нужен Docker")


def has_ipv6() -> bool:
    try:
        with socket.socket(socket.AF_INET6) as probe:
            probe.bind(("::1", 0))
    except OSError:
        return False
    return True


def require_ipv6() -> None:
    if not has_ipv6():
        if os.environ.get("CI"):
            pytest.fail("В CI нужен IPv6: без него часть обходов не проверяется")
        pytest.skip("на этом компьютере нет IPv6")


@dataclass
class Reply:
    status: int  # 0 — соединение разорвано или не установлено
    headers: dict = field(default_factory=dict)
    body: str = ""

    @property
    def seen(self) -> dict:
        """Что дошло до приложения."""
        return dict(line.split("=", 1) for line in self.body.splitlines() if "=" in line)


class Authority:
    """Удостоверяющий центр и выпущенные им клиентские сертификаты (только для тестов)."""

    def __init__(self, folder: Path, name: str):
        self.folder, self.name = folder, name
        self.pem = folder / f"{name}.pem"
        self._openssl("req", "-x509", *self._new_key(name), "-days", "30", "-out", str(self.pem))

    def _openssl(self, *args):
        run("openssl", *args)

    def _new_key(self, stem: str, subject: str = "") -> tuple:
        key = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes")
        return (*key, "-subj", f"/CN={subject or self.name}", "-keyout", str(self.folder / f"{stem}.key"))

    def issue(self, stem: str, subject: str, *validity) -> tuple:
        """Клиентский сертификат: параметры curl для него."""
        csr, pem, ext = (self.folder / f"{stem}.{kind}" for kind in ("csr", "pem", "ext"))
        ext.write_text("basicConstraints=CA:FALSE\n")
        self._openssl("req", *self._new_key(stem, subject), "-out", str(csr))
        ca = ("-CA", str(self.pem), "-CAkey", str(self.folder / f"{self.name}.key"), "-CAcreateserial")
        days = validity or ("-days", "30")
        self._openssl("x509", "-req", "-in", str(csr), *ca, *days, "-extfile", str(ext), "-out", str(pem))
        return ("--cert", str(pem), "--key", str(self.folder / f"{stem}.key"))


class Stand:
    """Nginx с конфигурацией проекта. ``limits=False`` снимает только ограничения частоты запросов."""

    def __init__(self, folder: Path, upstream: str = ECHO, mounts: tuple = (), limits: bool = True):
        self.id = f"stand-{uuid.uuid4().hex[:8]}"
        self.folder, self.upstream, self.mounts, self.limits = folder, upstream, mounts, limits
        self.nginx, self.web = f"{self.id}-nginx", f"{self.id}-web"

    def __enter__(self):
        live = self.folder / "letsencrypt/live/reduction.uz"
        live.mkdir(parents=True)
        names = "subjectAltName=DNS:reduction.uz,DNS:www.reduction.uz"
        key = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", str(live / "privkey.pem"))
        pem = ("-out", str(live / "fullchain.pem"))
        run("openssl", "req", "-x509", *key, "-days", "30", "-subj", "/CN=reduction.uz", "-addext", names, *pem)
        web = self.folder / "web.conf"
        web.write_text(self.upstream)
        try:
            run("docker", "network", "create", self.id)
            self._start(self.web, (web, "/etc/nginx/conf.d/default.conf"), options=("--network-alias", "web"))
            conf, main = ROOT / "deploy/nginx", self.folder / "reduction.conf"
            text = (conf / "reduction.conf").read_text()
            main.write_text(text if self.limits else re.sub(r"rate=\d+r/[sm];", "rate=1000r/s;", text))
            ports = ("127.0.0.1::80", "127.0.0.1::443", "127.0.0.1::8443", *(["[::1]::443"] if has_ipv6() else []))
            self._start(
                self.nginx,
                (main, "/etc/nginx/conf.d/default.conf"),
                (conf / "snippets", "/etc/nginx/snippets"),
                (self.folder / "letsencrypt", "/etc/letsencrypt"),
                *self.mounts,
                options=[option for port in ports for option in ("-p", port)],
            )
            self._wait()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        run("docker", "rm", "-f", self.nginx, self.web, check=False)
        run("docker", "network", "rm", self.id, check=False)

    def _start(self, name, *mounts, options=()):
        volumes = [option for source, target in mounts for option in ("-v", f"{source}:{target}:ro")]
        run("docker", "run", "-d", "--name", name, "--network", self.id, *options, *volumes, IMAGE)

    def _wait(self):
        for _ in range(40):
            if run("docker", "inspect", "-f", "{{.State.Running}}", self.nginx) != "true":
                raise RuntimeError(f"Nginx не запустился: {self.logs()}")
            if self.get("http://reduction.uz/", port=80).status:
                return
            time.sleep(0.25)
        raise RuntimeError("Nginx не отвечает")

    def logs(self) -> str:
        done = subprocess.run(["docker", "logs", self.nginx], capture_output=True, text=True)
        return done.stdout + done.stderr

    def address(self, port: int = 443, ipv6: bool = False) -> str:
        """Адрес на этом компьютере, по которому открыт порт контейнера."""
        lines = run("docker", "port", self.nginx, f"{port}/tcp").splitlines()
        return next(line for line in lines if line.startswith("[") == ipv6)

    def get(self, url: str, *options, port: int = 443, ipv6: bool = False) -> Reply:
        """Запрос через curl: имя сайта прежнее, соединение — со стендом. Проверяется Nginx, не сертификат."""
        target = f"::{self.address(port, ipv6)}"
        command = ("curl", "-sSki", "-m", "5", "--noproxy", "*", "--path-as-is", "--connect-to", target, *options, url)
        done = subprocess.run(command, capture_output=True, text=True, timeout=30)
        head, _, body = done.stdout.replace("\r\n", "\n").partition("\n\n")
        if not head.startswith("HTTP/"):
            return Reply(0)
        first, *rest = head.splitlines()
        headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in rest)}
        return Reply(int(first.split()[1]), headers, body)
