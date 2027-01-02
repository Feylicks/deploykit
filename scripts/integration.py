"""Build the bundled sample in an isolated Compose project."""

import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

from deploykit.config import detect
from deploykit.generators import generate

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    try:
        os.chdir(shutil.copytree(root / "examples/demo", Path(tmp) / "site"))
        c, _ = detect("docker", "localhost")
        c.database.engine = "postgresql"
        Path(".deploykit").mkdir(exist_ok=True)
        admin = Path(".deploykit/pg_admin")
        admin.write_text(secrets.token_hex(32))
        admin.chmod(0o600)
        Path("demo/.env").write_text("FAKE=canary")
        Path("demo/private").mkdir()
        Path("demo/private/secret.py").touch()
        for key in ("docker", "ignore", "compose"):
            generate(c, key, False)
        Path(".env").write_text("DJANGO_SECRET_KEY=" + secrets.token_hex(40))
        import yaml

        f = Path("compose.yaml")
        doc = yaml.safe_load(f.read_text())
        del doc["services"]["web"]["ports"]
        f.write_text(yaml.safe_dump(doc))

        def compose(*args):
            subprocess.run(
                ["docker", "compose", "-p", project, *args], check=True, timeout=600
            )

        project = "dk" + secrets.token_hex(6)
        try:
            compose("up", "-d", "--wait", "--wait-timeout", "90", "redis")
            compose(
                "exec",
                "-T",
                "redis",
                "sh",
                "-ec",
                'test "$(id -u)" != 0 && redis-cli set sample running && redis-cli save',
            )
            compose("restart", "redis")
            compose("up", "-d", "--wait", "--wait-timeout", "90", "redis")
            compose(
                "exec",
                "-T",
                "redis",
                "sh",
                "-ec",
                'test "$(redis-cli get sample)" = running',
            )
            compose("up", "-d", "--wait", "--wait-timeout", "90", "web")
            compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "postgres",
                "-d",
                "app",
                "-c",
                "SELECT 1",
            )
            compose("exec", "-T", "web", "python", "manage.py", "migrate", "--noinput")
            compose("exec", "-T", "web", "python", "manage.py", "check")
            compose(
                "exec",
                "-T",
                "web",
                "python",
                "-c",
                "import importlib.util,os;from pathlib import Path;assert all(importlib.util.find_spec(k) is None for k in ('pip','ensurepip','setuptools'));assert os.getuid()!=0 and not any(Path(p).exists() for p in ('/run/secrets/pg_admin','.deploykit/pg_admin','.env','demo/.env','demo/private/secret.py'))",
            )
            compose("restart", "web")
            compose("up", "-d", "--wait", "--wait-timeout", "90", "web")
        finally:
            compose("--profile", "tasks", "down", "-v", "--rmi", "local")
    finally:
        os.chdir(root)
