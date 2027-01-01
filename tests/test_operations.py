import subprocess
import sys
from pathlib import Path

import pytest
from test_core import project as project

from deploykit.database import transfer
from deploykit.doctor import diagnose
from deploykit.maintenance import execute, logs
from deploykit.providers import VPS, Docker, Passenger, deploy


def test_providers(project, monkeypatch):
    calls = []

    def run(*args, **kw):
        calls.append(args)
        return ""

    host = Passenger(project, run)
    with pytest.raises(PermissionError):
        host.restart()
    project.deployment.passenger_touch = True
    monkeypatch.setattr(sys, "prefix", "venv")
    host.preflight()
    host.restart()
    assert Path("tmp/restart.txt").exists()
    monkeypatch.setattr("deploykit.providers.runtime", lambda *args: True)
    host.prepare()
    assert calls[-1][2] == "check"
    vps = VPS(project, run)
    vps.restart()
    assert calls[-1][0] == "systemctl" and vps.logs(3)[0] == "journalctl"
    docker = Docker(project, run)
    with pytest.raises(ValueError):
        docker.preflight()
    Path(".env").touch()
    docker.preflight()
    docker.prepare()
    docker.restart()
    assert all("--rm" in args for args in calls if "run" in args)
    assert "--wait" in calls[-1] and docker.logs(2)[-1] == "web"


@pytest.mark.parametrize("status,expected", [(503, "partial"), (200, "success")])
def test_health_gate(project, monkeypatch, status, expected):
    Path("demo").mkdir()
    for f in ["demo/wsgi.py", "requirements.txt"]:
        Path(f).touch()
    monkeypatch.setattr(sys, "prefix", "venv")
    project.deployment.passenger_touch = True
    monkeypatch.setattr("deploykit.providers.http", lambda *args: {"status": status})
    monkeypatch.setattr("deploykit.providers.time.sleep", lambda n: None)
    monkeypatch.setattr(Passenger, "prepare", lambda self: None)
    commands = []
    monkeypatch.setattr(Passenger, "manage", lambda self, *args: commands.append(args))
    result = deploy(project, lambda *args: True, False, False, False, False, True)
    assert result["status"] == expected
    assert commands == [
        ("migrate", "--plan"),
        ("migrate", "--noinput"),
        ("collectstatic", "--noinput"),
    ]


def test_retention(project, monkeypatch):
    def action(command, sub=""):
        return execute(
            project,
            command,
            sub,
            lambda *a: True,
            "deploykit.yml",
            "",
            "",
            "",
            False,
            False,
            False,
        )

    project.backup.retention = 1
    uid = action("backup", "create")["backup"]
    action("backup", "create")
    assert action("backup", "prune")["expired"] == [uid]
    project.deployment.passenger_touch = True
    action("restart")
    monkeypatch.setattr(Passenger, "manage", lambda *args: None)
    assert action("migrate")["operation"] == "MIGRATE"
    assert action("static", "collect")["operation"] == "COLLECT"
    monkeypatch.setattr("deploykit.maintenance.logs", lambda *args: ["error #1", "ok"])
    assert action("status")["errors"] == ["error #1"]
    project.deployment.provider = "docker"
    requests = []
    monkeypatch.setattr(Docker, "compose", lambda self, *args: requests.append(args))
    action("restart")
    assert requests == [("restart", "web")]
    project.deployment.provider = "vps"
    monkeypatch.setattr("deploykit.maintenance.run", lambda *args, **kw: None)
    assert action("ssl", "provision")["operation"] == "PROVISION"


@pytest.mark.parametrize("engine", ["mysql", "postgresql", "mariadb"])
def test_native(project, monkeypatch, engine):
    monkeypatch.setenv("DEPLOYKIT_DB_NAME", "service")
    project.database.engine = engine
    calls = []

    def native(args, **kw):
        calls.append(args)
        if hasattr(kw.get("stdout"), "write"):
            kw["stdout"].write(b"dump")
        return subprocess.CompletedProcess(args, 0, stdout="")

    monkeypatch.setattr(subprocess, "run", native)

    def approve(*args):
        return True

    row = transfer(project, "", "", approve)
    transfer(project, row["id"], "service", approve)
    assert any(cmd[0] in ("pg_restore", "mysql", "mariadb") for cmd in calls)
    assert not any("--password=" in arg for cmd in calls for arg in cmd)


def test_log_stream(project, monkeypatch):
    host = Passenger(project)

    class Stream:
        stdout = ["error token=xxx", "ok"]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def wait(self, timeout):
            return 0

        def poll(self):
            return 0

    monkeypatch.setattr("subprocess.Popen", lambda *args, **kw: Stream())
    assert list(logs(host, 5, True)) == ["[redacted]", "ok"]
    with pytest.raises(ValueError):
        list(logs(host, -1, False))


def test_network_mock(project, monkeypatch):
    class Client:
        def __init__(self, **kw):
            assert not kw["follow_redirects"]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        status_code = 200
        headers = {}

        def stream(self, method, url):
            self.is_redirect = False
            assert method == "GET"
            assert url == "https://example.org/health/"
            return self

    monkeypatch.setattr("httpx.Client", Client)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a: [True])
    monkeypatch.setattr("deploykit.doctor.certificate", lambda *a: {"verified": True})
    assert all(r["status"] == "PASS" for r in diagnose(project, "network", online=True))
