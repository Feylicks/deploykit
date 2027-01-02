"""Create a disposable Linux initramfs for a real systemd PID 1 restart test."""

import os
import secrets
import shutil
import subprocess
from pathlib import Path

from deploykit.config import detect
from deploykit.generators import render

if not Path("/.dockerenv").exists() or not Path("/out").is_dir():
    raise SystemExit("Only run in the isolated Docker builder")
for sample in ("demo", "node"):
    root = Path("/srv/storefront")
    shutil.copytree(
        "/repo/examples/" + sample,
        root,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(
            ".env*",
            "node_modules",
            "*.sqlite*",
            "deploykit.yml",
            ".deploykit",
            "__pycache__",
        ),
    )
    os.chdir(root)
    c, _ = detect("vps", "localhost", "django" if sample == "demo" else "nodejs")
    c.project.name = "storefront"
    if sample == "demo":
        Path("gunicorn.conf.py").write_text(render(c, "gunicorn"))
        Path("/etc/storefront.env").write_text(
            "DJANGO_SECRET_KEY=" + secrets.token_hex(40)
        )
        Path(".venv/bin").mkdir(parents=True)
        Path(".venv/bin/gunicorn").symlink_to("/usr/local/bin/gunicorn")
    else:
        Path(".env").write_text("NODE_ENV=production\nPORT=8000\nHOST=127.0.0.1\n")
        Path(".env").chmod(0o600)
    Path("/etc/systemd/system/" + sample + ".service").write_text(render(c, "systemd"))
subprocess.run(["chown", "-R", "storefront:storefront", str(root)], check=True)
Path("/etc/systemd/system/verify.service").write_text("""[Unit]
Description=Verify DeployKit restarts
DefaultDependencies=no
FailureAction=poweroff-force
After=systemd-journald.socket
Wants=systemd-journald.socket
[Service]
Type=oneshot
Environment=PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
ExecStart=/bin/bash /verify.sh
StandardOutput=tty
StandardError=tty
TTYPath=/dev/console
TimeoutStartSec=600
""")
Path("/verify.sh").write_text(Path("/repo/scripts/hosting/verify.sh").read_text())
Path("/init").symlink_to("/lib/systemd/systemd")
shutil.copy(next(Path("/boot").glob("vmlinuz-*")), "/out/kernel")
os.chdir("/")
subprocess.run(
    [
        "bash",
        "-ec",
        """find . -xdev \\( -path ./out -o -path ./repo -o -path ./boot -o -path ./usr/lib/modules -o -path ./var/cache -o -path ./usr/share/doc -o -path ./usr/share/locale -o -path ./usr/share/man -o -path ./var/lib/apt -o -path ./etc/hosts -o -path ./etc/hostname -o -path ./etc/resolv.conf -o -path ./.dockerenv \\) -prune -o -print0 | cpio --null -o -H newc > /out/guest.cpio""",
    ],
    check=True,
)
