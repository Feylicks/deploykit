import os
import subprocess
from pathlib import Path

import pytest
from test_core import project as project

from deploykit.config import load, local
from deploykit.doctor import ProbeError, runtime
from deploykit.generators import bundle
from deploykit.maintenance import execute
from deploykit.providers import lock
from deploykit.recovery import private_file, state


@pytest.mark.parametrize(
    "data",
    [
        '{"password":"fixture"}',
        'DATABASE_URL="postgres://app:fixture@db/service"',
        'API_KEY="fixture"',
        "Authorization: Bearer example",
    ],
)
def test_credentials(project, data):
    local("unsafe.py").write_text(data)
    local("requirements.txt").touch()
    with pytest.raises(ValueError):
        bundle(project, True, False)
    assert not local("deployment.zip").exists()


def test_private_write(project):
    p = state() / "file"
    with pytest.raises(IOError), private_file(p) as f:
        f.write(b"partial")
        raise IOError()
    assert not list(state().iterdir())
    with private_file(p) as f:
        f.write(b"done")
    assert p.read_bytes() == b"done"
    if os.name == "posix":
        assert not p.stat().st_mode & 0o077
        state().chmod(0o755)
        with pytest.raises(PermissionError):
            state()


def test_duplicate(project):
    p = local("deploykit.yml")
    p.write_text(p.read_text() + "\nversion: 1\n")
    with pytest.raises(ValueError):
        load(p)


def test_concurrent_mutation(project):
    with lock(), pytest.raises(FileExistsError):
        execute(
            project,
            "migrate",
            "",
            lambda *a: True,
            "deploykit.yml",
            "",
            "",
            "",
            False,
            False,
            False,
        )


@pytest.mark.parametrize("status", range(21, 26))
def test_smtp_safe_error(project, monkeypatch, status):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess([], status, b"", b"private"),
    )
    with pytest.raises(ProbeError) as e:
        runtime(project, "smtp")
    assert "private" not in str(e.value)


def test_health_revision_and_redirects(project, monkeypatch):
    import httpx

    from deploykit.doctor import http

    calls = []
    original = httpx.Client

    def respond(req):
        calls.append(req.url.path)
        if req.url.path == "/loop":
            return httpx.Response(302, headers={"location": "/loop"})
        if req.url.path == "/other":
            return httpx.Response(
                302, headers={"location": "https://other.invalid/hidden"}
            )
        return httpx.Response(200, headers={"X-DeployKit-Revision": "abc"})

    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kw: original(transport=httpx.MockTransport(respond), **kw),
    )
    project.healthcheck.expected_revision = "old"
    assert not http(project, "/health/")["revision_ok"]
    project.healthcheck.expected_revision = "abc"
    assert http(project, "/health/")["revision_ok"]
    assert http(project, "/other", True)["status"] == 302
    assert "/hidden" not in calls
    with pytest.raises(httpx.TooManyRedirects):
        http(project, "/loop", True)


def test_prod_gate(project):
    from deploykit.providers import deploy

    project.security.enforce_https = False
    with pytest.raises(PermissionError):
        deploy(project, lambda *a: True, False, True, True, False, False)
    assert not local(".deploykit").exists()


def test_pem():
    from deploykit.maintenance import safe_lines

    assert list(
        safe_lines(
            [
                "-----BEGIN RSA PRIVATE KEY-----",
                "fixture",
                "-----END RSA PRIVATE KEY-----",
                "safe",
            ]
        )
    ) == ["[redacted]"] * 3 + ["safe"]


def test_dependency_check(project):
    from deploykit.doctor import requirements

    local("requirements.txt").write_text(
        "typer>9000\nmissing-deploykit-fixture\nDjango; python_version<'2'\n-r private.txt\nother @ https://user:pass@example.org\n"
    )
    assert requirements() == [
        "typer",
        "missing-deploykit-fixture",
        "manual review line 4",
        "manual review line 5",
    ]


def test_docker_packages(project):
    from deploykit.config import Config
    from deploykit.generators import render

    project.project.docker_packages = ["accounts"]
    assert "!accounts/**/*.py" in render(project, "ignore")
    project.project.docker_packages = ["media"]
    with pytest.raises(ValueError):
        Config.model_validate(project.model_dump())


@pytest.mark.parametrize("engine", ["postgresql", "mysql", "mariadb"])
def test_native_tls_and_partial_files(project, monkeypatch, engine):
    from deploykit.database import transfer

    project.database.engine = engine
    monkeypatch.setenv("DEPLOYKIT_DB_CA", "/trusted/ca.pem")
    monkeypatch.setenv("DEPLOYKIT_DB_HOST", "db.internal")
    monkeypatch.setenv("DEPLOYKIT_DB_NAME", "shop")

    def failure(args, **options):
        if engine == "postgresql":
            assert options["env"]["PGSSLMODE"] == "verify-full"
            assert options["env"]["PGSSLROOTCERT"] == "/trusted/ca.pem"
        else:
            assert "--ssl-ca=/trusted/ca.pem" in args
            assert (
                "--ssl-verify-server-cert"
                if engine == "mariadb"
                else "--ssl-mode=VERIFY_IDENTITY"
            ) in args
        options["stdout"].write(b"partial")
        raise subprocess.TimeoutExpired(args, 1)

    monkeypatch.setattr(subprocess, "run", failure)
    with pytest.raises(subprocess.TimeoutExpired):
        transfer(project, "", "", lambda *args: True)
    assert not list(state().iterdir())
    monkeypatch.setenv("DEPLOYKIT_DB_PORT", "70000")
    with pytest.raises(ValueError):
        transfer(project, "", "", lambda *args: True)


def test_missing_backup_server(project, monkeypatch):
    from deploykit.database import transfer

    monkeypatch.setenv("DEPLOYKIT_DB_NAME", "missing.sqlite3")
    with pytest.raises(ValueError):
        transfer(project, "", "", lambda *args: True)
    for name in ("../escape", "-invalid", "bad;target"):
        monkeypatch.setenv("DEPLOYKIT_DB_NAME", name)
        with pytest.raises(ValueError):
            transfer(project, "", "", lambda *args: True)


def test_docker_boundary(project):
    import yaml

    from deploykit.generators import generate, render

    project.database.engine = "postgresql"
    data = yaml.safe_load(render(project, "compose"))
    assert data["services"]["db"]["secrets"] == ["pg_admin"]
    for service in ("web", "worker", "beat"):
        s = data["services"][service]
        assert not s.get("secrets") and s["environment"]["POSTGRES_PASSWORD"] == ""
        assert s["cap_drop"] == ["ALL"]
    generate(project, "docker", False)
    assert (
        local(".dockerignore").exists()
        and "COPY . ." not in local("Dockerfile").read_text()
    )
    local("Dockerfile.dockerignore").touch()
    with pytest.raises(PermissionError):
        generate(project, "docker", False)


def test_workflow_permissions():
    import re
    from pathlib import Path

    import yaml

    for file in (Path(__file__).resolve().parents[1] / ".github/workflows").glob(
        "*.yml"
    ):
        doc = yaml.safe_load(file.read_text())
        assert doc["permissions"] == {"contents": "read"}
        for name, job in doc["jobs"].items():
            if name == "publish":
                assert (
                    "APPROVED_" in job["if"]
                    and job["permissions"]["id-token"] == "write"
                )
            for step in job["steps"]:
                if "uses" in step:
                    assert re.search(r"@[0-9a-f]{40}$", step["uses"])
                    if step["uses"].startswith("actions/checkout@"):
                        assert not step["with"]["persist-credentials"]


def test_db_build_and_renewal(project):
    import yaml

    from deploykit.generators import render

    project.database.engine = "postgresql"
    db = yaml.safe_load(render(project, "compose"))["services"]["db"]
    recipe = db["build"]["dockerfile_inline"].strip()
    source = (
        Path(__file__).resolve().parents[1] / "scripts/services/Database.Dockerfile"
    )
    assert recipe == source.read_text().split("\n\n")[0].replace(" AS pg", "")
    assert "su-exec postgres" in recipe and "@sha256:" in recipe
    assert db["volumes"] == ["pg_alpine:/var/lib/postgresql/data"]
    project.deployment.provider = "cpanel"
    with pytest.raises(PermissionError):
        render(project, "renewal")
    project.deployment.provider = "vps"
    project.security.enforce_https = True
    hook = render(project, "renewal")
    assert "RENEWED_LINEAGE" in hook and hook.index("nginx -t") < hook.index(
        "nginx -s reload"
    )


def test_runtime_recipes(project):
    import yaml

    from deploykit.generators import PYTHON_DIGESTS, render

    fixtures = Path(__file__).resolve().parents[1] / "scripts/services"
    project.project.python_version = "3.12"
    docker = render(project, "docker")
    assert docker.startswith(
        (fixtures / "Python.Dockerfile").read_text().strip() + "\n"
    )
    for version, digest in PYTHON_DIGESTS.items():
        project.project.python_version = version
        assert render(project, "docker").startswith(
            f"FROM python:{version}-alpine@sha256:{digest} AS runtime\n"
        )
    project.project.python_version = "3.99"
    with pytest.raises(ValueError):
        render(project, "docker")
    services = yaml.safe_load(render(project, "compose"))["services"]
    redis = services["redis"]
    assert (
        redis["build"]["dockerfile_inline"].strip()
        == (fixtures / "Redis.Dockerfile").read_text().strip()
    )
    assert redis["read_only"] and redis["cap_drop"] == ["ALL"] and "ports" not in redis
    for service in ("worker", "beat"):
        assert (
            services[service]["depends_on"]["redis"]["condition"] == "service_healthy"
        )
