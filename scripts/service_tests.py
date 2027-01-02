"""Disposable integration suite. No host ports, external volumes or published images."""

import os
import secrets
import subprocess
import sys
from pathlib import Path


def main():
    base = Path(__file__).resolve().parent / "services"
    env = {
        **os.environ,
        "DK_PASS": secrets.token_hex(32),
        "DK_ROOT": secrets.token_hex(32),
    }
    prefix = [
        "docker",
        "compose",
        "--env-file",
        os.devnull,
        "-f",
        str(base / "compose.yml"),
        "-p",
        "dk" + secrets.token_hex(8),
    ]

    def compose(*args):
        subprocess.run([*prefix, *args], cwd=base, env=env, check=True, timeout=1200)

    if "--wheel" in sys.argv:
        wheel = Path(sys.argv[sys.argv.index("--wheel") + 1]).resolve(strict=True)
        if wheel.suffix != ".whl":
            raise ValueError("expected wheel")
        prefix.extend(["-f", str(base / "wheel.yml")])
        env["DK_WHEEL_DIR"] = wheel.parent.as_posix()
        env["DK_WHEEL"] = wheel.name
    if "--no-build" not in sys.argv:
        compose("build", "runner")
    try:
        compose(
            "up",
            "-d",
            "--wait",
            "--wait-timeout",
            "150",
            "pg",
            "mysql",
            "maria",
            "cache",
        )
        compose("run", "--rm", "--no-deps", "runner")
    finally:
        compose("down", "--volumes", "--remove-orphans", "--rmi", "local")


if __name__ == "__main__":
    main()
