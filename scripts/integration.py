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
            compose("up", "-d", "--wait", "--wait-timeout", "90", "web")
            compose("exec", "-T", "web", "python", "manage.py", "migrate", "--noinput")
            compose("exec", "-T", "web", "python", "manage.py", "check")
            compose(
                "exec",
                "-T",
                "web",
                "python",
                "-c",
                "import os;from pathlib import Path;assert os.getuid()!=0 and not any(Path(p).exists() for p in ('.env','demo/.env','demo/private/secret.py'))",
            )
            compose("restart", "web")
            compose("up", "-d", "--wait", "--wait-timeout", "90", "web")
        finally:
            compose("down", "-v", "--rmi", "local")
    finally:
        os.chdir(root)
