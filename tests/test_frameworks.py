import json
from pathlib import Path

import pytest
from test_cli import invoke

from deploykit import providers, web
from deploykit.config import load
from deploykit.doctor import diagnose
from deploykit.generators import render


@pytest.fixture(params=["nodejs", "laravel"])
def site(request, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    lar = request.param == "laravel"
    Path("package.json").write_text(json.dumps({"scripts": {"start": "node app.js"}}))
    if lar:
        for d in ["public", "storage", "bootstrap/cache"]:
            Path(d).mkdir(parents=True)
        for f in ["artisan", "public/index.php"]:
            Path(f).touch()
        Path("composer.json").write_text('{"require":{"laravel/framework":"^12"}}')
    Path("composer.lock" if lar else "package-lock.json").write_text("{}")
    Path(".env").write_text(
        "APP_ENV=production\nAPP_DEBUG=false\nAPP_KEY=sample\nDB_CONNECTION=sqlite\n"
        if lar
        else "NODE_ENV=production\n"
    )
    Path(".env.example").write_text("OPTIONAL=\n")
    Path(".env").chmod(0o600)
    result = invoke(monkeypatch, capsys, "init")
    assert result["config"]["project"]["framework"] == request.param
    return load(Path("deploykit.yml"))


def test_checks(site, monkeypatch, capsys):
    fw = site.project.framework
    monkeypatch.setattr(web, "run", lambda *a, **kw: "Laravel Framework")
    monkeypatch.setattr(web.shutil, "which", lambda name: name)
    diagnose(site, live=True)
    assert invoke(monkeypatch, capsys, "doctor", "--category", fw)["summary"]["PASS"]
    assert invoke(monkeypatch, capsys, "deploy", "--dry-run")["migrate"] == (
        fw == "laravel"
    )
    assert invoke(monkeypatch, capsys, "package", code=2)["error"]
    assert (
        invoke(monkeypatch, capsys, "deploy", "--target", "vps", "--dry-run")[
            "provider"
        ]
        == "vps"
    )
    assert invoke(monkeypatch, capsys, "generate", "docker")["created"]
    assert "manage.py" not in Path("Dockerfile").read_text()
    assert ".env" in Path(".dockerignore").read_text()
    assert "staticfiles" not in render(site, "nginx")
    with pytest.raises(ValueError):
        render(site, "passenger")


def test_deployment(site, monkeypatch):
    commands = []

    def execute(self, *args, **kwargs):
        commands.append(args)

    class TestDocker(providers.Docker):
        def __init__(self, config):
            super().__init__(config, execute.__get__(self))

    monkeypatch.setitem(providers.providers, "docker", TestDocker)
    monkeypatch.setattr(providers, "http", lambda *args: {"status": 200})
    result = providers.deploy(
        site, lambda *args: True, False, False, False, False, True
    )
    assert result["status"] == "success"
    assert ("artisan" in str(commands)) == (site.project.framework == "laravel")
    assert "manage.py" not in str(commands)
    with pytest.raises(ValueError):
        providers.Docker(site).manage("shell")
    Path(".env").write_text("APP_DEBUG=true\nNODE_ENV=test")
    with pytest.raises(ValueError):
        providers.Docker(site).preflight()


def test_invalid(site):
    lar = site.project.framework == "laravel"
    path = Path("composer.json" if lar else "package.json")
    for value in ("[]", "not-json"):
        path.write_text(value)
        with pytest.raises(ValueError):
            web.manifest(path.name)
    path.write_text("{}")
    assert not web.entry(lar)
    if lar:
        with pytest.raises(ValueError):
            web.detect_web("docker", "localhost", "laravel")


@pytest.mark.parametrize("target", ["vps", "cpanel"])
def test_direct(site, target):
    site.deployment.provider = target
    site.project.name = "storefront"
    site.deployment.cpanel_user = "storefront"
    site.deployment.passenger_touch = True
    calls = []
    host = providers.Direct(site, lambda *args, **opts: calls.append(args))
    assert isinstance(providers.host_for(site), providers.Direct)
    with pytest.raises(PermissionError):
        host.preflight()
    diagnose(site, "hosting")
    rendered = "".join(render(site, k) for k in host.files)
    host.prepare()
    host.restart()
    assert host.logs(4)
    assert "manage.py" not in str(calls)
    if site.project.framework == "laravel":
        assert "dk-storefront.sock" in rendered and "index.php" in rendered
        host.manage("migrate", "--plan")
        host.manage("migrate", "--noinput")
        assert "--pretend" in calls[-2] and "--force" in calls[-1]
    else:
        assert (
            "PassengerAppType node" if target == "cpanel" else "NoNewPrivileges=true"
        ) in rendered
        with pytest.raises(ValueError):
            host.manage("migrate")
        with pytest.raises(ValueError):
            render(site, "fpm")
    if target == "cpanel":
        site.deployment.cpanel_user = "root"
        with pytest.raises(PermissionError):
            render(site, "apache")


@pytest.mark.parametrize("provider", ["vps", "cpanel"])
def test_direct_preflight(site, provider, monkeypatch):
    site.deployment.provider = provider
    host = providers.Direct(site, lambda *args: None)
    monkeypatch.setattr(host, "verify_account", lambda: None)
    if host.php:
        cached = Path("bootstrap/cache/config.php")
        cached.touch()
        with pytest.raises(PermissionError):
            host.preflight()
        cached.unlink()
    elif host.panel:
        with pytest.raises(PermissionError):
            host.preflight()
        site.deployment.passenger_touch = True
        Path("server.cjs").touch()
    else:
        with pytest.raises(ValueError):
            host.preflight()
        Path(".env").write_text("NODE_ENV=production\nHOST=127.0.0.1\nPORT=8000\n")
    host.preflight()
    Path(".env").write_text(
        "NODE_ENV=test\nAPP_ENV=production\nAPP_KEY=sample\nAPP_DEBUG=true\n"
    )
    with pytest.raises(ValueError):
        host.preflight()
    Path(".env").write_text("")
    with pytest.raises(PermissionError):
        host.preflight()
