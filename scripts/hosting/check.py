"""Never run on a host. The Docker wrapper mounts the sample and package read-only."""

import os
import pwd
import secrets
import shutil
import signal
import ssl
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZipFile

import httpx
import yaml

from deploykit.config import detect
from deploykit.generators import bundle, generate

if not Path("/.dockerenv").exists() or not Path("/repo/demo/manage.py").exists():
    raise SystemExit("Use scripts/hosting_tests.py")
cpanel = sys.argv[1] == "cpanel"
root = Path("/home/storefront/app" if cpanel else "/srv/storefront")
source = Path("/tmp/storefront")
cert = Path("/etc/letsencrypt/live/localhost")
user = pwd.getpwnam("storefront")
identity = dict(user=user.pw_uid, group=user.pw_gid, extra_groups=[])
env = {
    **os.environ,
    "HOME": user.pw_dir,
    "PIP_NO_INDEX": "1",
    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
}


def run(*args, app=False):
    return subprocess.run(
        args, check=True, timeout=40, env=env, **(identity if app else {})
    )


def put(path, data):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(data)


def prepare():
    shutil.copytree(
        "/repo/demo",
        source,
        ignore=shutil.ignore_patterns(
            ".env*", "*.sqlite3", "__pycache__", "deploykit.yml", ".deploykit", "*.zip"
        ),
    )
    os.chdir(source)
    put("demo/static/site.css", "body { color: navy; }")
    with Path("demo/settings.py").open("a") as f:
        f.write("""
INSTALLED_APPS.append("demo")
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO","https")
""")
    # A per-container secret stays outside the deployment bundle.
    settings = Path("demo/settings.py")
    settings.write_text(
        settings.read_text().replace(
            'os.environ["DJANGO_SECRET_KEY"]', 'Path("/run/app-secret").read_text()'
        )
    )
    put("/run/app-secret", secrets.token_hex(48))
    Path("/run/app-secret").chmod(0o600)
    shutil.chown("/run/app-secret", user="storefront")
    put(
        "demo/urls.py",
        """from pathlib import Path
import os
from django.http import JsonResponse
from django.urls import path
revision=Path(__file__).with_name("revision.py").read_text().strip()
def health(request):
    response=JsonResponse({"secure":request.is_secure(),"uid":os.getuid(),"pid":os.getpid(),"host":request.get_host(),"forwarded":request.headers.get("Forwarded"),"client":request.headers.get("X-Forwarded-For")})
    response["X-DeployKit-Revision"]=revision
    return response
urlpatterns=[path("health/",health)]
""",
    )
    put("demo/revision.py", "first")
    c, _ = detect(sys.argv[1], "localhost")
    c.deployment.passenger_touch = cpanel
    c.deployment.cpanel_user = "storefront" if cpanel else None
    c.healthcheck.expected_revision = "first"
    if cpanel:
        bundle(c, True, False)
        with ZipFile("deployment.zip") as z:
            for n in z.namelist():
                dest = (root / Path(n).relative_to("deployment")).resolve()
                if not dest.is_relative_to(root):
                    raise ValueError()
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(n))
    else:
        shutil.copytree(source, root)
    os.chdir(root)
    put("deploykit.yml", yaml.safe_dump(c.model_dump()))
    for folder in ("data", "media", "public", "tmp"):
        Path(folder).mkdir(exist_ok=True)
    put("media/private.txt", "private fixture")
    run(
        sys.executable, "-m", "venv", "--without-pip", "--system-site-packages", ".venv"
    )
    py = str(root / ".venv/bin/python")
    put(".venv/bin/gunicorn", f"#!{py}\nfrom gunicorn.app.wsgiapp import run\nrun()\n")
    Path(".venv/bin/gunicorn").chmod(0o755)
    run("chown", "-R", "storefront:storefront", str(root))
    if cpanel:
        run(py, "diagnostics.py", app=True)
        run(py, "deploy.py", app=True)
    else:
        run(py, "manage.py", "check", "--deploy", "--fail-level", "WARNING", app=True)
    run(py, "manage.py", "migrate", "--noinput", app=True)
    if cpanel:
        run(py, "collect_static.py", app=True)
    else:
        run(py, "manage.py", "collectstatic", "--noinput", app=True)
    put("staticfiles/.hidden", "private fixture")
    Path("staticfiles/link.txt").symlink_to(root / "media/private.txt")
    cert.mkdir(parents=True)
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=DNS:localhost",
            "-out",
            str(cert / "fullchain.pem"),
            "-keyout",
            str(cert / "privkey.pem"),
        ],
        stderr=subprocess.PIPE,
        timeout=25,
        check=True,
    )
    return c


def wait_ready(client, rev):
    for _ in range(45):
        try:
            response = client.get("https://localhost/health/")
            if _ == 2:
                print(
                    "Readiness response",
                    response.status_code,
                    response.headers.get("location"),
                    response.text[:140],
                )
            if (
                response.status_code == 200
                and response.headers.get("x-deploykit-revision") == rev
            ):
                return response.json()
        except httpx.TransportError as exc:
            if _ == 2:
                print(type(exc).__name__)
        time.sleep(0.5)
    raise RuntimeError("Application did not serve expected revision " + rev)


def verify(client):
    body = wait_ready(client, "first")
    assert (
        body["uid"] == user.pw_uid and body["secure"] and body["host"] == "localhost"
    ), body
    response = client.get("http://localhost/health/")
    assert (
        response.status_code == 308
        and response.headers["location"] == "https://localhost/health/"
    ), response
    response = client.get("https://localhost/static/site.css")
    assert response.status_code == 200 and "navy" in response.text, response
    for url in (
        "media/private.txt",
        "static/.hidden",
        "static/link.txt",
        ".env",
        "manage.py",
        "static/",
    ):
        res = client.get("https://localhost/" + url)
        assert (
            res.status_code in (400, 403, 404) and "private fixture" not in res.text
        ), (url, res.status_code)
    res = client.get(
        "https://localhost/static/site.css", headers={"Host": "invalid.test"}
    )
    assert res.status_code in (400, 403, 404), res.status_code
    res = client.get(
        "https://localhost/health/",
        headers={
            "X-Forwarded-Proto": "http",
            "X-Forwarded-For": "192.0.2.3",
            "Forwarded": "for=192.0.2.3",
            "X-Forwarded-Ssl": "off",
        },
    )
    assert (
        res.status_code == 200
        and res.json()["secure"]
        and not res.json()["forwarded"]
        and res.json()["client"] != "192.0.2.3"
    ), res.status_code
    print("TLS, UID, host, forwarding, static, symlink and private paths passed")
    return body["pid"]


def apache(c, client):
    generate(c, "apache", False)
    shutil.copyfile(
        "deploykit-apache.conf", "/etc/apache2/sites-enabled/storefront.conf"
    )
    put(
        "/etc/apache2/conf-enabled/fixture.conf",
        "ServerName localhost\nPassengerDisableSecurityUpdateCheck on\nPassengerStatThrottleRate 0\n",
    )
    home = Path(user.pw_dir)
    home.chmod(0o700)
    run("apache2ctl", "-t")
    run("apache2ctl", "start")
    try:
        for _ in range(20):
            try:
                assert client.get("https://localhost/health/").status_code == 403
                break
            except httpx.TransportError:
                time.sleep(0.2)
        else:
            raise RuntimeError("Apache failed to start")
        # Allow just the Apache worker group to traverse this test account.
        shutil.chown(home, group="www-data")
        home.chmod(0o710)
        print("Confirmed Apache traversal failure and applied group search permission")
        pid = verify(client)
        time.sleep(1.1)
        put("demo/revision.py", "second")
        run(".venv/bin/python", "restart.py", app=True)
        assert wait_ready(client, "second")["pid"] != pid
        time.sleep(1.1)
        put("demo/revision.py", "third")
        run(
            ".venv/bin/python",
            "-m",
            "deploykit",
            "restart",
            "--confirm",
            "RESTART",
            "--json",
            app=True,
        )
        wait_ready(client, "third")
        print("Passenger archive and CLI restarts passed")
        # Trust the disposable local certificate only inside this test container.
        import certifi

        with Path(certifi.where()).open("ab") as trust:
            trust.write(b"\n" + (cert / "fullchain.pem").read_bytes())
        time.sleep(1.1)
        put("demo/revision.py", "release4")
        c.healthcheck.expected_revision = "release4"
        put("deploykit.yml", yaml.safe_dump(c.model_dump()))
        run(
            ".venv/bin/python",
            "-m",
            "deploykit",
            "deploy",
            "--target",
            "cpanel",
            "--approve-migrations",
            "--confirm",
            "DEPLOY",
            "--json",
            app=True,
        )
        wait_ready(client, "release4")
        print("Local cPanel deployment and revision gate passed")
    finally:
        if sys.exc_info()[0]:
            print(Path("/var/log/apache2/error.log").read_text()[-5000:])
        run("apache2ctl", "stop")


def vps(c, client):
    Path("/etc/nginx/sites-enabled/default").unlink(missing_ok=True)
    site = "/etc/nginx/sites-enabled/storefront.conf"
    for k in ("nginx-bootstrap", "nginx", "gunicorn", "systemd"):
        generate(c, k, False)
    shutil.copyfile("deploykit-bootstrap.conf", site)
    put("/var/www/letsencrypt/.well-known/acme-challenge/sample", "proof")
    run("nginx", "-t")
    run("nginx")
    try:
        assert (
            client.get("http://localhost/.well-known/acme-challenge/sample").text
            == "proof"
        )
        assert client.get("http://localhost/health/").status_code == 503
        shutil.copyfile("deploykit.conf", site)
        run("nginx", "-t")
        run("nginx", "-s", "reload")
        run("systemd-analyze", "verify", str(root / "deploykit.service"))
        args = [".venv/bin/gunicorn", "-c", "gunicorn.conf.py", "demo.wsgi:application"]
        run(*args, "--check-config", app=True)
        gun = subprocess.Popen(args, env=env, **identity)
        try:
            first = verify(client)
            put("demo/revision.py", "second")
            gun.send_signal(signal.SIGHUP)
            assert wait_ready(client, "second")["pid"] != first
            print("Nginx ACME bootstrap, systemd syntax and Gunicorn reload passed")
        finally:
            gun.terminate()
            gun.wait(timeout=12)
        assert client.get("https://localhost/health/").status_code == 502
    finally:
        run("nginx", "-s", "quit")


try:
    c = prepare()
    with httpx.Client(
        verify=ssl.create_default_context(cafile=str(cert / "fullchain.pem")),
        trust_env=False,
        timeout=4,
    ) as client:
        (apache if cpanel else vps)(c, client)
except Exception:
    for path in ("/var/log/apache2/error.log", "/var/log/nginx/error.log"):
        if Path(path).is_file():
            print(Path(path).read_text()[-1800:])
    raise
