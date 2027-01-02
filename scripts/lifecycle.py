"""Isolated Docker tests without privileged containers or host cgroup mounts."""

import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
fixture = repo / "scripts/hosting"
name = "dklife" + secrets.token_hex(5)
pebble = "ghcr.io/letsencrypt/pebble@sha256:0c81f05db371f436c97fb894bd6d2ab8fc9c8e2ce40f8bef8a8e15941bcd75ef"
mounts = [
    item
    for p in ("src", "examples/node", "examples/demo", "scripts/hosting")
    for item in ("-v", f"{repo / p}:/repo/{p}:ro")
]


def docker(*args, check=True, **kw):
    return subprocess.run(["docker", *args], check=check, timeout=900, **kw)


def build(stage):
    if "--no-build" not in sys.argv:
        docker(
            "build",
            "-f",
            fixture / "Lifecycle.Dockerfile",
            "--target",
            stage,
            "-t",
            "dk-" + stage + ":010",
            fixture,
        )


def restart():
    build("guest")
    build("runner")
    docker("volume", "create", name)
    try:
        docker(
            "run",
            "--rm",
            "--network",
            "none",
            *mounts,
            "-v",
            name + ":/out",
            "dk-guest:010",
            "python",
            "/repo/scripts/hosting/guest.py",
        )
        result = docker(
            "run",
            "--rm",
            "--network",
            "none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "-v",
            name + ":/out:ro",
            "dk-runner:010",
            "timeout",
            "720",
            "qemu-system-x86_64",
            "-accel",
            "tcg",
            "-cpu",
            "max",
            "-m",
            "2048",
            "-nodefaults",
            "-display",
            "none",
            "-serial",
            "stdio",
            "-nic",
            "none",
            "-no-reboot",
            "-kernel",
            "/out/kernel",
            "-initrd",
            "/out/guest.cpio",
            "-append",
            "console=ttyS0 rdinit=/init systemd.unit=verify.service systemd.show_status=1 panic=1 quiet",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        output = result.stdout.decode(errors="replace")
        print(output[-4000:])
        if result.returncode or "RESTARTS PASSED" not in output:
            raise RuntimeError("systemd test failed")
    finally:
        docker("volume", "rm", name, check=False)


def renewal():
    build("renewal")
    with tempfile.TemporaryDirectory() as folder:
        cert = Path(folder) / "ca.pem"
        docker("network", "create", "--internal", name)
        try:
            docker(
                "run",
                "-d",
                "--network",
                name,
                "--network-alias",
                "deploykit.test",
                "--name",
                name,
                "-v",
                f"{fixture / 'pebble.json'}:/pebble.json:ro",
                "-e",
                "PEBBLE_VA_NOSLEEP=1",
                "-e",
                "PEBBLE_WFE_NONCEREJECT=0",
                pebble,
                "-config",
                "/pebble.json",
            )
            docker("cp", name + ":/test/certs/pebble.minica.pem", cert)
            docker(
                "run",
                "--rm",
                "--network",
                "container:" + name,
                *mounts,
                "-v",
                f"{cert}:/ca.pem:ro",
                "dk-renewal:010",
                "python",
                "/repo/scripts/hosting/renew.py",
            )
        except Exception:
            docker("logs", "--tail", "15", name, check=False)
            raise
        finally:
            docker("rm", "-f", name, check=False)
            docker("network", "rm", name, check=False)


if __name__ == "__main__":
    if "--restart" not in sys.argv:
        renewal()
    if "--renewal" not in sys.argv:
        restart()
