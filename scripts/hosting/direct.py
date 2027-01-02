"""Disposable container only. Exercise generated web server configurations."""

import os
import secrets
import shutil
import ssl
import subprocess
import sys
import time
from pathlib import Path

import httpx

from deploykit.config import detect
from deploykit.generators import generate
from deploykit.providers import host_for

if not Path("/.dockerenv").is_file() or not Path("/repo/node/server.cjs").exists():
    raise SystemExit("Run inside the hosting fixture")

provider, framework = sys.argv[1:]
panel = provider == "cpanel"
php = framework == "laravel"
root = Path("/home/storefront/app" if panel else "/srv/storefront")
source = Path("/home/storefront/fixture" if php else "/repo/node")
shutil.copytree(source, root)
os.chdir(root)
Path("public").mkdir(exist_ok=True)
Path("public/.secret").write_text("private-value")
Path("public/ok.txt").write_text("hello")
if php:
    Path("public/other.php").write_text("private-value")
    Path("database/database.sqlite").touch()
Path(".env").write_text(
    (
        "APP_ENV=production\nAPP_DEBUG=false\nAPP_KEY="
        + secrets.token_hex(16)
        + "\nDB_CONNECTION=sqlite\nSESSION_DRIVER=array\nCACHE_STORE=array\nLOG_CHANNEL=stderr\n"
    )
    if php
    else "NODE_ENV=production\nHOST=127.0.0.1\nPORT=8000\n"
)
Path(".env").chmod(0o600)
c, _ = detect(provider, "localhost")
c.project.name = "storefront"
c.deployment.cpanel_user = "storefront"
c.deployment.passenger_touch = True
host = host_for(c)
for key in host.files:
    generate(c, key, False)


def run(*args):
    subprocess.run(args, check=True, timeout=45)


run("chown", "-R", "storefront:storefront", str(root))
run("chmod", "711", "/home/storefront")
root.chmod(0o755)
cert = Path("/etc/letsencrypt/live/localhost")
cert.mkdir(parents=True)
run(
    "openssl",
    "req",
    "-x509",
    "-newkey",
    "ec",
    "-pkeyopt",
    "ec_paramgen_curve:prime256v1",
    "-nodes",
    "-days",
    "1",
    "-subj",
    "/CN=localhost",
    "-addext",
    "subjectAltName=DNS:localhost",
    "-keyout",
    str(cert / "privkey.pem"),
    "-out",
    str(cert / "fullchain.pem"),
)
if not panel and not php:
    shutil.copy("deploykit.service", "/etc/systemd/system/storefront.service")
    run("systemd-analyze", "verify", "storefront.service")
pid = os.fork()
if not pid:
    os.setgroups([])
    import pwd

    user = pwd.getpwnam("storefront")
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
    os.environ.update(
        USER="storefront",
        LOGNAME="storefront",
        HOME=user.pw_dir,
        COMPOSER_DISABLE_NETWORK="1",
        npm_config_offline="true",
    )
    if not panel and not php:
        # systemd is not PID 1. Verify its unit above and run the same foreground command.
        host.execute = lambda *a, **kw: (
            "" if a[0] == "systemctl" else subprocess.check_output(a, **kw)
        )
    host.preflight()
    host.prepare()
    if php:
        host.manage("migrate", "--plan")
        host.manage("migrate", "--noinput")
    if panel or php:
        host.restart()
    else:
        subprocess.Popen(["/usr/bin/node", "--env-file=.env", "/usr/bin/npm", "start"])
    os._exit(0)
if os.waitpid(pid, 0)[1]:
    raise RuntimeError("deployment failed")
if php:
    Path("/tmp/fpm.conf").write_text(
        "[global]\nerror_log=/tmp/fpm.log\ninclude="
        + str(root / "deploykit-fpm.conf")
        + "\n"
    )
    run("php-fpm", "-y", "/tmp/fpm.conf", "-D")
if panel:
    shutil.copy("deploykit-apache.conf", "/etc/apache2/sites-enabled/app.conf")
    run("apachectl", "configtest")
    run("apachectl", "start")
else:
    Path("/etc/nginx/sites-enabled/default").unlink(missing_ok=True)
    shutil.copy("deploykit.conf", "/etc/nginx/sites-enabled/app")
    run("nginx", "-t")
    run("nginx")
with httpx.Client(
    base_url="https://localhost",
    trust_env=False,
    verify=ssl.create_default_context(cafile=str(cert / "fullchain.pem")),
) as client:
    for i in range(15):
        try:
            result = client.get(c.healthcheck.path)
            if result.status_code == 200:
                break
        except httpx.TransportError:
            pass
        time.sleep(1)
    else:
        for file in (
            "/var/log/apache2/error.log",
            "/var/log/nginx/error.log",
            "/tmp/fpm.log",
        ):
            if Path(file).exists():
                print(Path(file).read_text()[-1400:])
        raise RuntimeError("health failed")
    for url in ["/.env", "/.secret", "/../.env"] + (["/other.php"] if php else []):
        response = client.get(url)
        assert response.status_code in (400, 403, 404), (url, response.status_code)
    assert client.get(
        c.healthcheck.path, headers={"Host": "invalid.example"}
    ).status_code in (400, 403, 404)
    if php or panel:
        assert client.get("/ok.txt").text == "hello"
    print(provider, framework, "HTTPS passed")
