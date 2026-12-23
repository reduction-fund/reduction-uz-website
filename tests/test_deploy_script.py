"""Возврат прежней версии при сбое развёртывания (deploy/server/reduction-deploy).

Сценарий и Git настоящие, Docker подставной: он помнит, какая версия запущена, и ломается
по заданию. Сценарий работает только от root и только с каталогами root, поэтому без root
тесты пропускаются; в CI для них отдельный шаг через sudo.
"""

import http.server
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.geteuid() != 0, reason="сценарий развёртывания запускается только от root")

SCRIPT = Path(__file__).resolve().parent.parent / "deploy/server/reduction-deploy"
VISITOR = "203.0.113.7"  # адрес-образец: журналы контейнеров не должны попадать в вывод

FAKE_DOCKER = r"""#!%(python)s -I
import json, re, sys, time
from pathlib import Path

ROOT = Path(%(root)r)
STATE = ROOT / "state.json"
state = json.loads(STATE.read_text())
args = sys.argv[1:]


def save():
    STATE.write_text(json.dumps(state))


def record(line):
    with open(ROOT / "calls.txt", "a") as calls:
        calls.write(line + "\n")


if args[:2] == ["image", "inspect"]:
    sys.exit(0 if args[2] in state["images"] else 1)
if args[:2] == ["image", "tag"]:
    state["images"][args[3]] = state["images"][args[2]]
    save()
    sys.exit()
if args[:2] == ["image", "prune"]:
    record("prune")
    sys.exit()
if args[0] == "inspect":
    if "RestartCount" in args[2]:
        grown = int((time.time() - state["crashing_since"]) * 5) if state["crashing_since"] else 0
        print(args[3], state["restarts"] + grown)
    else:
        print(state["health"])
    sys.exit()

assert args[:2] == ["compose", "--project-directory"], args
app, command, rest = Path(args[2]), args[3], args[4:]
services = re.findall(r"^  (\w+):$", (app / "docker-compose.yml").read_text(), re.M)
broken = state["broken"] if state["images"].get("reduction-web:latest") in state["broken_versions"] else ""

if command == "config":
    print("\n".join(services) if "--services" in rest else "", end="")
elif command == "build":
    if broken == "build":
        sys.exit("сборка не удалась")
    state["images"]["reduction-web:latest"] = (app / "version").read_text().strip()
    save()
elif command == "run":
    pass
elif command == "up":
    version = state["images"]["reduction-web:latest"]
    record("up " + version + " " + " ".join(rest))
    time.sleep(state["up_seconds"])
    if state["running_version"] != version:
        state.update(running_version=version, web="web-" + version, restarts=0, crashing_since=0)
    state["health"] = "starting"
    state["running"] = []
    if broken == "crash":
        state["crashing_since"] = time.time()
    save()
    if broken in ("crash", "hang"):
        time.sleep(60)
    if broken == "up":
        sys.exit("Error: failed to bind host port 0.0.0.0:443: address already in use")
    state["health"] = "unhealthy" if broken == "unhealthy" else "healthy"
    lost = state["lost_once"].pop(version, "")
    state["running"] = [name for name in services if name not in (broken, lost)]
    save()
elif command == "ps":
    if "--services" in rest:
        print("\n".join(state["running"]))
    elif "-q" in rest or "-aq" in rest:
        print(state["web"])
elif command == "logs":
    print("web-1  | %(visitor)s GET /")
elif command == "restart":
    record("restart " + rest[0] + " " + (app / "deploy/nginx/site.conf").read_text().strip())
elif command == "exec":
    sys.exit(1 if broken == "check" else 0)
else:
    sys.exit("неизвестная команда: " + command)
"""

COMPOSE = "services:\n  db:\n  web:\n  nginx:\n  bot:\n"


class GitHubAPI(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        sha = self.path.split("head_sha=")[1][:40]
        run = {
            "head_sha": sha,
            "path": ".github/workflows/ci.yml",
            "event": "push",
            "head_branch": "main",
            "status": "completed",
            "conclusion": "success",
            "head_repository": {"full_name": "reduction-fund/reduction-uz-website"},
        }
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"workflow_runs": [run]}).encode())

    def log_message(self, *args):
        pass


class Server:
    """Сервер в миниатюре: рабочая копия, образы и запущенные контейнеры прежней версии «old»."""

    def __init__(self, root: Path, api: str):
        self.root, self.api = root, api
        self.app, self.origin, self.log = root / "app", root / "origin.git", root / "deploy.log"
        self.bin = root / "bin"
        self.bin.mkdir()
        self.command("docker", FAKE_DOCKER % {"python": sys.executable, "root": str(root), "visitor": VISITOR})
        self.command("logger", "#!/bin/sh\n")
        self.command("backup", "#!/bin/sh\n")
        source = SCRIPT.read_text()
        assert source.count("export PATH=/") == 1
        self.script = self.command("reduction-deploy", source.replace("export PATH=/", f"export PATH={self.bin}:/"))

        self.git("init", "-q", "--bare", "-b", "main", self.origin)
        self.git("clone", "-q", self.origin, self.app)
        self.git("symbolic-ref", "HEAD", "refs/heads/main", cwd=self.app)
        self.old = self.commit({"docker-compose.yml": COMPOSE, "version": "old", "deploy/nginx/site.conf": "conf-old"})
        self.state = {
            "images": {"reduction-web:latest": "old"},
            "running_version": "old",
            "running": ["db", "web", "nginx", "bot"],
            "web": "web-old",
            "health": "healthy",
            "restarts": 7,  # прежний контейнер когда-то перезапускался: это не признак сбоя
            "crashing_since": 0,
            "up_seconds": 0,
            "broken": "",
            "broken_versions": ["new"],
            "lost_once": {},  # {версия: сервис, который не поднимется при первом запуске}
        }

    def command(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)
        return path

    def git(self, *args, cwd=None):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
        command = ["git", *identity, *args]
        result = subprocess.run(command, cwd=cwd, check=True, capture_output=True, text=True)  # noqa: S603
        return result.stdout.strip()

    def commit(self, files):
        for name, text in files.items():
            path = self.app / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text + "\n")
        self.git("add", "-A", cwd=self.app)
        self.git("commit", "-q", "-m", "версия", cwd=self.app)
        self.git("push", "-q", "origin", "HEAD:main", cwd=self.app)
        return self.git("rev-parse", "HEAD", cwd=self.app)

    def release(self, **files):
        """Новая версия «new» в main; рабочая копия сервера остаётся на прежней."""
        self.new = self.commit({"version": "new"} | files)
        self.git("reset", "-q", "--hard", self.old, cwd=self.app)

    def start(self, **state):
        (self.root / "state.json").write_text(json.dumps(self.state | state))
        env = {
            "REDUCTION_DEPLOY_APP_DIR": self.app,
            "REDUCTION_DEPLOY_REPO_URL": self.origin,
            "REDUCTION_DEPLOY_GITHUB_API": self.api,
            "REDUCTION_DEPLOY_BACKUP_SCRIPT": self.bin / "backup",
            "REDUCTION_DEPLOY_BACKUP_ENV_FILE": self.root / "backup.env",
            "REDUCTION_DEPLOY_BACKUP_LOG": self.root / "backup.log",
            "REDUCTION_DEPLOY_LOCK_FILE": self.root / "lock",
            "REDUCTION_DEPLOY_LOG": self.log,
            "REDUCTION_DEPLOY_HEALTH_TIMEOUT": 4,
        }
        return subprocess.Popen(  # noqa: S603
            [self.script, self.new],
            env={key: str(value) for key, value in env.items()},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )

    def deploy(self, **state):
        process = self.start(**state)
        output, _ = process.communicate(timeout=60)
        return process.returncode, output

    def now(self):
        state = json.loads((self.root / "state.json").read_text())
        return {
            "код": {self.old: "old", self.new: "new"}[self.git("rev-parse", "HEAD", cwd=self.app)],
            "образ": state["images"]["reduction-web:latest"],
            "запущено": state["running_version"],
            "сервисы": state["running"],
        }

    def calls(self):
        path = self.root / "calls.txt"
        return path.read_text().splitlines() if path.exists() else []


def version(name, services=("db", "web", "nginx", "bot")):
    return {"код": name, "образ": name, "запущено": name, "сервисы": list(services)}


@pytest.fixture
def server():
    api = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHubAPI)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    # Не tmp_path: каталоги над рабочей копией тоже должны быть доступны для записи только root.
    root = Path(tempfile.mkdtemp(prefix="reduction-deploy-test-", dir="/var/lib"))
    try:
        yield Server(root, f"http://127.0.0.1:{api.server_port}")
    finally:
        api.shutdown()
        shutil.rmtree(root)


def test_successful_deployment_stays_on_new_version(server):
    server.release()
    code, output = server.deploy()
    assert code == 0, output
    assert server.now() == version("new")
    assert "Готово: развёрнут" in output and "возврат" not in output
    assert server.calls() == ["up new -d", "prune"]  # Nginx не менялся и не перезапускался


@pytest.mark.parametrize("broken", ["up", "crash", "hang", "unhealthy", "bot", "check"])
def test_previous_version_returns_when_new_one_does_not_work(server, broken):
    server.release()
    started = time.monotonic()
    code, output = server.deploy(broken=broken)
    assert code == 70, output
    assert server.now() == version("old")
    assert server.calls() == ["up new -d", "up old -d --remove-orphans"]
    assert "ПРЕЖНЯЯ ВЕРСИЯ ВОЗВРАЩЕНА" in output and "Готово" not in output
    if broken == "crash":
        assert "web не запускается" in output
        assert time.monotonic() - started < 15

    # Журналы неудачной версии — только в файле на сервере, доступном root
    assert VISITOR not in output and VISITOR in server.log.read_text()
    assert stat.S_IMODE(server.log.stat().st_mode) == 0o600
    assert output.strip().splitlines()[-1] in server.log.read_text()


def test_next_deployment_works_after_return(server):
    server.release()
    assert server.deploy(broken="crash")[0] == 70
    code, output = server.deploy()
    assert code == 0, output
    assert server.now() == version("new")


def test_nginx_is_restarted_with_previous_configuration(server):
    server.release(**{"deploy/nginx/site.conf": "conf-new"})
    code, output = server.deploy(broken="check")
    assert code == 70, output
    assert [call for call in server.calls() if "nginx" in call] == ["restart nginx conf-new", "restart nginx conf-old"]


def test_database_changes_are_reported_and_not_reverted(server):
    server.release(**{"core/migrations/0009_new_table.py": "", "core/migrations/__init__.py": ""})
    code, output = server.deploy(broken="up")
    assert code == 70, output
    assert "База не возвращается, данные на месте: core/migrations/0009_new_table.py\n" in output


def test_return_is_repeated_when_a_service_was_still_stopping(server):
    server.release()
    code, output = server.deploy(broken="up", lost_once={"old": "bot"})
    assert code == 70, output
    assert "Повторная попытка" in output
    assert server.now() == version("old")


@pytest.mark.parametrize("case", ["previous version is broken too", "no previous image"])
def test_failed_return_asks_for_help(server, case):
    server.release()
    changes = {"broken_versions": ["old", "new"]} if case.startswith("previous") else {"images": {}}
    code, output = server.deploy(broken="up", **changes)
    assert code == 71, output
    assert "вернуть прежнюю версию автоматически не удалось" in output
    assert "ВОЗВРАЩЕНА" not in output


def test_failure_before_start_does_not_touch_containers(server):
    server.release()
    code, output = server.deploy(broken="build", broken_versions=["old"])
    assert code == 1, output
    assert server.now() == version("old")
    assert server.calls() == []


@pytest.mark.parametrize(("broken", "result"), [("", "new"), ("up", "old")])
def test_lost_connection_does_not_interrupt_deployment(server, broken, result):
    server.release()
    process = server.start(broken=broken, up_seconds=1)
    for line in process.stdout:
        if "Запуск новой версии" in line:
            break
    process.stdout.close()  # связь с GitHub оборвалась
    assert process.wait(timeout=60) == (70 if broken else 0)
    assert server.now() == version(result)
    assert ("ВЕРСИЯ ВОЗВРАЩЕНА" if broken else "Готово: развёрнут") in server.log.read_text()


@pytest.mark.parametrize("stop", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_interrupted_deployment_returns_previous_version(server, stop):
    server.release()
    process = server.start(broken="hang")
    for line in process.stdout:
        if "Запуск новой версии" in line:
            break
    time.sleep(1)
    os.killpg(process.pid, stop)
    output, _ = process.communicate(timeout=60)
    assert process.returncode == 70, output
    assert server.now() == version("old")
