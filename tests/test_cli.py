import json
import os
import sys
from pathlib import Path

import pytest
from test_core import project as project

from deploykit.cli import main


def invoke(monkeypatch, capsys, *args, code=0):
    monkeypatch.setattr(sys, "argv", ["deploykit", *args, "--json"])
    if code:
        with pytest.raises(SystemExit) as err:
            main()
        assert err.value.code == code
    else:
        main()
    return json.loads(capsys.readouterr().out)


def test_cli(project, monkeypatch, capsys):
    def call(*args, **kw):
        return invoke(monkeypatch, capsys, *args, **kw)

    assert call("version")["DeployKit"] == "0.1.0"
    assert call("init", "--dry-run")["config"]["version"] == 1
    assert call("doctor", "--category", "media", code=1)["summary"]["FAILED"]
    assert call("fix", "--media", "--yes", code=2)["error"]
    assert call("fix", "--media", "--dry-run")["plan"]
    assert call("media", "fix", "--confirm", "FIX")["kind"] == "repair"
    assert call("media", "check")["summary"]["PASS"] >= 2
    assert (
        call("configure", "--domain", "demo.org", "--confirm", "CONFIGURE")[
            "deployment"
        ]["domain"]
        == "demo.org"
    )
    assert call("generate", "healthcheck")["created"]
    assert call("deploy", "--target", "vps", "--dry-run")["provider"] == "vps"
    Path("requirements.txt").touch()
    assert call("package", "--dry-run")["archive"]
    assert call("update")["installed"]
    assert call("migrate", "--dry-run")["operation"] == "MIGRATE"
    assert call("restart", "--dry-run")["operation"] == "RESTART"
    assert call("backup", "verify")["verified"] >= 1
    uid = call("backup", "create", "--confirm", "BACKUP")["backup"]
    assert call("backup", "list")[0]["id"] == uid
    assert call("rollback", "--id", uid, "--confirm", "RESTORE")["kind"] == "restore"
    assert call("env", "generate")["created"]
    Path(".env").write_text("PASSWORD=very-private\n")
    assert "very-private" not in str(call("env", "list"))
    assert call("email", "test", "--recipient", "x@example.org", "--dry-run")["to"]
    assert call("email", "test", "--recipient", "x@example.org", "--yes", code=2)[
        "error"
    ]
    assert call(
        "email", "test", "--recipient", "x@example.org\n", "--confirm", "SEND", code=2
    )["error"]
    assert call("ssl", "provision", "--dry-run")["operation"] == "PROVISION"


def test_offline(project, monkeypatch):
    from deploykit.doctor import diagnose

    monkeypatch.setattr("deploykit.doctor.run", lambda *args: "")
    rows = diagnose(project)
    assert len(rows) == len({r["id"] for r in rows})
    assert all(
        r["status"] == "SKIPPED" for r in rows if r["category"] in ("network", "email")
    )


def test_smtp_mock(project, monkeypatch, capsys):
    sent = []
    monkeypatch.setattr(
        "deploykit.maintenance.runtime", lambda c, *args: sent.append(args) or True
    )
    assert invoke(
        monkeypatch,
        capsys,
        "email",
        "test",
        "--recipient",
        "a@b.org",
        "--confirm",
        "SEND",
    )["accepted"]
    assert sent == [("smtp", "a@b.org")]


def test_real_site(tmp_path, monkeypatch):
    import shutil

    from deploykit.config import detect
    from deploykit.doctor import runtime

    monkeypatch.chdir(
        shutil.copytree(
            Path(__file__).resolve().parents[1] / "examples/demo", tmp_path / "site"
        )
    )
    monkeypatch.setenv("DJANGO_SECRET_KEY", os.urandom(40).hex())
    c, _ = detect("docker", "localhost")
    assert runtime(c, "startup", "demo.wsgi")
    assert runtime(
        c, "info", "localhost", "/static/", "staticfiles", "/media/", "media"
    )["hosts"]


def test_terminal(project, monkeypatch, capsys):
    monkeypatch.setattr(
        sys, "argv", ["deploykit", "doctor", "--category", "media", "--no-color"]
    )
    with pytest.raises(SystemExit):
        main()
    text = capsys.readouterr().out
    assert "FAILED" in text and "\x1b" not in text
    monkeypatch.setattr(
        sys,
        "argv",
        ["deploykit", "init", "--config", "custom.yml", "--non-interactive"],
    )
    main()
    assert Path("custom.yml").is_file()


def test_explicit_live_check(project, monkeypatch, capsys):
    monkeypatch.setattr(
        "deploykit.doctor.runtime",
        lambda *args: {
            "debug": False,
            "hosts": True,
            "cookies": True,
            "csrf": True,
            "key": True,
            "https": True,
        },
    )
    monkeypatch.setattr("deploykit.doctor.run", lambda *args: "")
    data = invoke(monkeypatch, capsys, "security", "audit", "--live")
    assert data["summary"]["PASS"] >= 6
    assert invoke(monkeypatch, capsys, "deploy", "--confirm", "DEPLOY", code=2)["error"]
    assert invoke(monkeypatch, capsys, "generate", "unknown", "--debug", code=2)[
        "error"
    ]
    assert invoke(monkeypatch, capsys, "status", "--config", "../test.yml", code=2)[
        "error"
    ]
    monkeypatch.setattr("deploykit.ssh.capabilities", lambda domain: {"python3": True})
    assert invoke(monkeypatch, capsys, "status", "--ssh")["python3"]


def test_live_database(tmp_path, monkeypatch):
    import shutil
    import subprocess

    from deploykit.config import detect
    from deploykit.doctor import runtime

    monkeypatch.chdir(
        shutil.copytree(
            Path(__file__).resolve().parents[1] / "examples/demo", tmp_path / "site"
        )
    )
    monkeypatch.setenv("DJANGO_SECRET_KEY", os.urandom(40).hex())
    c, _ = detect("docker", "localhost")
    with pytest.raises(RuntimeError):
        runtime(c, "pending")
    assert not Path("data/app.sqlite3").exists()
    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput"], check=True, timeout=30
    )
    assert runtime(c, "db")["vendor"] == "sqlite"
    assert runtime(c, "pending") == []
