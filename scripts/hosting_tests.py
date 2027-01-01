"""Test hosted Django inside two disposable network-isolated containers."""

import subprocess
import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    tag = "deploykit-hosting-test:010"
    if "--no-build" not in sys.argv:
        subprocess.run(
            ["docker", "build", "-t", tag, "scripts/hosting"],
            cwd=root,
            check=True,
            timeout=1200,
        )
    failed = []
    for provider in ("cpanel", "vps"):
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--init",
                "--network",
                "none",
                "--mount",
                f"type=bind,src={root}/src,dst=/repo/src,readonly",
                "--mount",
                f"type=bind,src={root}/scripts/hosting,dst=/repo/scripts/hosting,readonly",
                "--mount",
                f"type=bind,src={root}/examples/demo,dst=/repo/demo,readonly",
                tag,
                "python",
                "-u",
                "/repo/scripts/hosting/check.py",
                provider,
            ],
            check=False,
            timeout=210,
        )

        if result.returncode:
            failed.append(provider)
    if failed:
        raise SystemExit("Hosting verification failed for " + ", ".join(failed))


if __name__ == "__main__":
    main()
