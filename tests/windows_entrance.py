"""Вход в админку с Windows: admin.cmd → PowerShell → SSH → Edge → закрытый порт сервера.

Запускается на одноразовой машине GitHub (.github/workflows/windows-entrance.yml): создаёт пользователя,
настраивает SSH-сервер и добавляет сертификат в доверенные. На своём компьютере не запускать.
Сервер здесь же: OpenSSH на порту 22 и HTTPS-заглушка вместо Nginx на 127.0.0.1:8443.
"""

import http.server
import os
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = ROOT / "deploy/windows/admin.cmd"
SECRET, LOCAL_PORT = "stand-path", 18443
SYSTEM, ADMINS = "*S-1-5-18:F", "*S-1-5-32-544:F"
requests: list[tuple[str, str]] = []


def sh(*args, check=True, **kwargs) -> str:
    done = subprocess.run(args, capture_output=True, timeout=180, stdin=subprocess.DEVNULL, **kwargs)
    output = (done.stdout + done.stderr).decode("utf-8", "replace")
    if check and done.returncode:
        raise SystemExit(f"{args[0]} — код {done.returncode}: {output}")
    return output


def powershell(command: str, **kwargs) -> str:
    """Windows PowerShell 5.1 — тот, что есть в каждой Windows."""
    return sh("powershell", "-NoProfile", "-Command", command, **kwargs)


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        requests.append((self.headers.get("Host", ""), self.path))
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<title>stand</title>admin entrance")

    def log_message(self, *args):
        pass


def start_site(work: Path) -> Path:
    openssl = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
    pem, key = work / "site.pem", work / "site.key"
    names = "subjectAltName=DNS:reduction.uz"
    command = [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=reduction.uz"]
    sh(*command, "-addext", names, "-keyout", str(key), "-out", str(pem))
    sh("certutil", "-addstore", "-f", "Root", str(pem))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem, key)
    site = http.server.ThreadingHTTPServer(("127.0.0.1", 8443), Site)
    site.socket = context.wrap_socket(site.socket, server_side=True)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    return pem


def start_ssh_server() -> str:
    """Пользователь deploy и вход только по ключу, как на сервере. Возвращает открытый ключ сервера."""
    powershell(
        "if (-not (Get-Service sshd -ErrorAction SilentlyContinue)) "
        "{ Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null };"
        "$p = ConvertTo-SecureString ('Aa1!' + [guid]::NewGuid()) -AsPlainText -Force;"
        "New-LocalUser deploy -Password $p | Out-Null; Add-LocalGroupMember -SID S-1-5-32-545 -Member deploy;"
        "Start-Service sshd; Stop-Service sshd"
    )
    folder = Path(os.environ["PROGRAMDATA"]) / "ssh"
    keys = folder / "entrance_keys"
    client = Path.home() / ".ssh"
    client.mkdir(exist_ok=True)
    (client / "id_ed25519").unlink(missing_ok=True)
    sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(client / "id_ed25519"))
    keys.write_text((client / "id_ed25519.pub").read_text())
    sh("icacls", str(keys), "/inheritance:r", "/grant", SYSTEM, "/grant", ADMINS)
    sh("icacls", str(keys), "/setowner", "*S-1-5-32-544")
    (folder / "sshd_config").write_text(
        "ListenAddress 127.0.0.1\nPasswordAuthentication no\nAuthorizedKeysFile __PROGRAMDATA__/ssh/entrance_keys\n"
        "SyslogFacility LOCAL0\nLogLevel DEBUG1\n"
    )
    powershell("Start-Service sshd")
    return (folder / "ssh_host_ed25519_key.pub").read_text()


def trust(host_key: str) -> None:
    """Компьютер владельца уже подключался к серверу по имени reduction.uz."""
    kind, value, *_ = host_key.split()
    (Path.home() / ".ssh/known_hosts").write_text(f"reduction.uz {kind} {value}\n")


def tunnel_answers(pem: Path, seconds: int) -> bool:
    context = ssl.create_default_context(cafile=str(pem))
    context.check_hostname = False
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context))
    for _ in range(seconds):
        try:
            return b"admin entrance" in opener.open(f"https://127.0.0.1:{LOCAL_PORT}/check", timeout=3).read()
        except OSError:
            time.sleep(1)
    return False


def filled_launcher(work: Path) -> Path:
    text = LAUNCHER.read_bytes().decode()
    assert text.count("\r\n") == text.count("\n"), "admin.cmd должен храниться с CRLF"
    values = {'"ADMIN_PATH="': f'"ADMIN_PATH={SECRET}"', '"SERVER_IP="': '"SERVER_IP=127.0.0.1"'}
    for old, new in {**values, '"LOCAL_PORT=8443"': f'"LOCAL_PORT={LOCAL_PORT}"'}.items():
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    # Папка с пробелом и кириллицей: так файл обычно и лежит у пользователя.
    path = work / "Рабочий стол" / "admin.cmd"
    path.parent.mkdir()
    path.write_bytes(text.encode())
    return path


def launch(command: list) -> subprocess.Popen:
    return subprocess.Popen(command, creationflags=subprocess.CREATE_NEW_CONSOLE)


def stop(process: subprocess.Popen) -> None:
    sh("taskkill", "/F", "/T", "/PID", str(process.pid), check=False)
    for image in ("msedge.exe", "ssh.exe"):
        sh("taskkill", "/F", "/IM", image, check=False)
    time.sleep(1)


def main() -> None:
    if sys.platform != "win32" or not os.environ.get("GITHUB_ACTIONS"):
        raise SystemExit("Только для одноразовой машины GitHub Actions")
    sys.stdout.reconfigure(encoding="utf-8")
    work = Path(os.environ["RUNNER_TEMP"]) / "entrance"
    work.mkdir()
    pem = start_site(work)
    host_key = start_ssh_server()
    trust(host_key)
    print(powershell("$PSVersionTable.PSVersion.ToString()").strip(), sh("ssh", "-V").strip())

    unfilled = subprocess.run(["cmd", "/c", str(LAUNCHER)], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    assert unfilled.returncode == 1 and "SERVER_IP" in unfilled.stdout.decode("utf-8", "replace")
    print("OK: незаполненный файл объясняет, что вписать")

    target = "deploy@127.0.0.1"
    assert powershell(f"ssh -o BatchMode=yes -o HostKeyAlias=reduction.uz {target} echo shell").strip() == "shell"
    print("OK: обычный вход по SSH из PowerShell")

    manual = f"ssh -N -o HostKeyAlias=reduction.uz -L 127.0.0.1:{LOCAL_PORT}:127.0.0.1:8443 {target}"
    process = launch(["powershell", "-NoProfile", "-Command", manual])
    assert tunnel_answers(pem, 20), "соединение из PowerShell не открыло закрытый порт"
    stop(process)
    print("OK: команда ssh в PowerShell открывает закрытый порт")

    launcher = filled_launcher(work)
    requests.clear()
    process = launch(["powershell", "-NoProfile", "-Command", f"& '{launcher}'"])
    wanted = ("reduction.uz", f"/{SECRET}/")
    for _ in range(60):
        if wanted in requests:
            break
        time.sleep(1)
    seen, up = list(requests), tunnel_answers(pem, 1)
    stop(process)
    assert wanted in seen, f"Edge не дошёл до закрытого порта; соединение: {up}; запросы: {seen}"
    print("OK: admin.cmd открыл в Edge https://reduction.uz/<адрес>/ через SSH, сертификат принят")

    trust((Path.home() / ".ssh/id_ed25519.pub").read_text())  # любой чужой ключ
    process = launch(["cmd", "/c", str(launcher)])
    assert not tunnel_answers(pem, 8), "подменённый сервер не должен приниматься"
    stop(process)
    print("OK: сервер с другим ключом не принимается")


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        log = Path(os.environ.get("PROGRAMDATA", "")) / "ssh/logs/sshd.log"
        print(
            "Журнал SSH-сервера:",
            *(log.read_text(errors="replace").splitlines()[-40:] if log.exists() else ["нет"]),
            sep="\n",
        )
        raise
