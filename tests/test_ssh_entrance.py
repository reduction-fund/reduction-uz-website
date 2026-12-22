"""Настоящий SSH: владелец попадает к закрытому порту сервера, ключ GitHub Actions — нет."""

import getpass
import http.server
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SSHD = shutil.which("sshd") or "/usr/sbin/sshd"
WRAPPER = ROOT / "deploy/server/reduction-deploy-ssh"
SHA = "0" * 40


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def answers(port: int, timeout: float = 5) -> bool:
    """Отвечает ли по локальному порту «закрытый вход» сервера."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            return opener.open(f"http://127.0.0.1:{port}/", timeout=2).read() == b"admin entrance"
        except OSError:
            time.sleep(0.1)
    return False


class Entrance(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"admin entrance")

    def log_message(self, *args):
        pass


class Server:
    def __init__(self, folder: Path):
        self.folder, self.port = folder, free_port()
        for name in ("host", "owner", "github", "other_host"):
            command = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(folder / name)]
            subprocess.run(command, check=True)
        # Строка с ограничениями — та же, что в инструкции по настройке сервера.
        docs = (ROOT / "docs/DEPLOYMENT.md").read_text()
        restriction = re.search(r'^(restrict,command="[^"]+") ssh-ed25519 ', docs, re.M)[1]
        assert "/usr/local/sbin/reduction-deploy-ssh" in restriction
        restriction = restriction.replace("/usr/local/sbin/reduction-deploy-ssh", f"bash {WRAPPER}")
        keys = [(folder / "owner.pub").read_text(), f"{restriction} {(folder / 'github.pub').read_text()}"]
        (folder / "allowed").write_text("".join(keys))
        self.trust("host")
        if os.getuid() == 0:
            Path("/run/sshd").mkdir(exist_ok=True)
        options = {
            "ListenAddress": "127.0.0.1",
            "PasswordAuthentication": "no",
            "PermitRootLogin": "prohibit-password",
            "StrictModes": "no",
            "AuthorizedKeysFile": folder / "allowed",
            "PidFile": "none",
        }
        flags = [flag for name, value in options.items() for flag in ("-o", f"{name}={value}")]
        command = [SSHD, "-D", "-e", "-f", "/dev/null", "-h", str(folder / "host"), "-p", str(self.port), *flags]
        self.log = (folder / "sshd.log").open("w")
        self.process = subprocess.Popen(command, stderr=self.log)

    def trust(self, key: str):
        """Компьютер владельца уже подключался к серверу по имени reduction.uz."""
        kind, value, *_ = (self.folder / f"{key}.pub").read_text().split()
        (self.folder / "known_hosts").write_text(f"reduction.uz {kind} {value}\n")

    def client(self, key: str) -> list:
        known = ("-o", f"UserKnownHostsFile={self.folder / 'known_hosts'}", "-o", "BatchMode=yes")
        return ["-F", "none", "-p", str(self.port), "-i", str(self.folder / key), "-o", "IdentitiesOnly=yes", *known]

    @contextmanager
    def tunnel(self, key: str, target: int):
        """Команда ssh из admin.cmd: меняются только адрес, порты и пользователь этого стенда."""
        local = free_port()
        line = re.search(r"^ssh (.+)$", (ROOT / "deploy/windows/admin.cmd").read_text(), re.M)[1].strip()
        values = {"%LOCAL_PORT%": str(local), "%SERVER_IP%": "127.0.0.1", ":8443": f":{target}"}
        for name, value in {**values, "deploy@": f"{getpass.getuser()}@"}.items():
            assert name in line
            line = line.replace(name, value)
        process = subprocess.Popen(["ssh", *self.client(key), *line.split()], stderr=subprocess.PIPE)
        try:
            yield local
        finally:
            process.terminate()
            process.communicate(timeout=5)

    def run(self, key: str, *command) -> subprocess.CompletedProcess:
        address = ["-o", "HostKeyAlias=reduction.uz", f"{getpass.getuser()}@127.0.0.1"]
        full = ["ssh", *self.client(key), *address, *command]
        return subprocess.run(full, capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL)


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    if not Path(SSHD).exists():
        if os.environ.get("CI"):
            pytest.fail("В CI нужен сервер OpenSSH")
        pytest.skip("нужен сервер OpenSSH")
    server = Server(tmp_path_factory.mktemp("ssh"))
    try:
        for _ in range(50):
            if server.run("owner", "true").returncode == 0:
                break
            time.sleep(0.1)
        else:
            pytest.fail((server.folder / "sshd.log").read_text())
        yield server
    finally:
        server.process.terminate()
        server.process.wait(timeout=5)
        server.log.close()


@pytest.fixture(scope="module")
def entrance():
    """Порт, который слушает только 127.0.0.1 сервера."""
    site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Entrance)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    yield site.server_address[1]
    site.shutdown()


def test_owner_key_opens_entrance_by_server_ip(server, entrance):
    with server.tunnel("owner", entrance) as port:
        assert answers(port)
    # Обычный вход по SSH этим же ключом тоже работает.
    assert server.run("owner", "echo", "shell").stdout == "shell\n"


def test_replaced_server_is_not_trusted(server, entrance):
    """Подключение по IP проверяет тот же ключ сервера, что и подключение по имени."""
    server.trust("other_host")
    try:
        with server.tunnel("owner", entrance) as port:
            assert not answers(port, timeout=2)
    finally:
        server.trust("host")


def test_github_key_cannot_open_entrance(server, entrance):
    with server.tunnel("github", entrance) as port:
        assert not answers(port, timeout=2)


@pytest.mark.parametrize("command", [(), ("id",), ("sudo", "-n", "/usr/local/sbin/reduction-deploy", SHA, ";", "id")])
def test_github_key_runs_nothing_but_deployment(server, command):
    result = server.run("github", *command)
    assert (result.returncode, result.stdout) == (77, "")


def test_github_key_still_reaches_deployment(server):
    """Развёртывание доходит до своего сценария: ограничение не отклоняет команду из workflow."""
    workflow = (ROOT / ".github/workflows/deploy.yml").read_text()
    assert "sudo -n /usr/local/sbin/reduction-deploy" in workflow
    result = server.run("github", f"sudo -n /usr/local/sbin/reduction-deploy {SHA}")
    assert result.returncode not in (0, 77) and "разрешено только развёртывание" not in result.stderr
