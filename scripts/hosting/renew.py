"""Certbot HTTP-01 against the isolated Pebble ACME server, never a public CA."""

import os
import socket
import ssl
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

from deploykit.config import detect
from deploykit.generators import render

if not Path("/.dockerenv").exists() or not Path("/ca.pem").exists():
    raise SystemExit("Use the Docker fixture")
domain = "deploykit.test"
directory = "https://localhost:14000/dir"
os.environ["REQUESTS_CA_BUNDLE"] = "/ca.pem"
os.chdir("/repo/examples/node")
c, _ = detect("vps", domain)
conf = Path("/etc/nginx/sites-enabled/default")
conf.unlink(missing_ok=True)
conf.write_text(render(c, "nginx-bootstrap"))
Path("/var/www/letsencrypt").mkdir(parents=True, exist_ok=True)


def run(*args):
    subprocess.run(args, timeout=120, check=True)


run("nginx")
ctx = ssl.create_default_context(cafile="/ca.pem")
for i in range(30):
    try:
        urlopen(directory, context=ctx, timeout=2).close()
        break
    except OSError:
        time.sleep(1)
else:
    raise RuntimeError("Local ACME directory unavailable")
run(
    "certbot",
    "certonly",
    "--server",
    directory,
    "--webroot",
    "-w",
    "/var/www/letsencrypt",
    "-d",
    domain,
    "--non-interactive",
    "--agree-tos",
    "--register-unsafely-without-email",
    "--no-eff-email",
)
conf.write_text(render(c, "nginx"))
run("nginx", "-t")
run("nginx", "-s", "reload")
root = (
    urlopen("https://localhost:15000/roots/0", context=ctx, timeout=5).read().decode()
)
trust = ssl.create_default_context(cadata=root)


def served():
    for _ in range(30):
        try:
            with (
                socket.create_connection(("127.0.0.1", 443), timeout=3) as raw,
                trust.wrap_socket(raw, server_hostname=domain) as tls,
            ):
                return tls.getpeercert()["serialNumber"]
        except OSError:
            time.sleep(1)
    raise RuntimeError("No trusted site certificate")


before = served()
hook = Path("/tmp/reload")
hook.write_text(render(c, "renewal"))
hook.chmod(0o700)
run(
    "certbot",
    "renew",
    "--server",
    directory,
    "--cert-name",
    domain,
    "--non-interactive",
    "--force-renewal",
    "--no-random-sleep-on-renew",
    "--deploy-hook",
    str(hook),
)
for _ in range(30):
    if served() != before:
        break
    time.sleep(1)
else:
    raise RuntimeError("Stale TLS certificate")
print("Verified HTTP-01 issuance, renewal, deploy hook and live TLS serial rotation")
