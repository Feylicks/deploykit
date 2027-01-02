"""Run only inside the isolated Compose runner."""

import json
import os
import secrets
import shutil
import ssl
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult


def run(*args, code=0):
    p = subprocess.run(
        [sys.executable, *args], capture_output=True, text=True, timeout=60
    )
    assert os.environ["DK_PASS"] not in p.stdout + p.stderr
    if p.returncode != code:
        print(args[:4], p.returncode, p.stdout[-400:], p.stderr[-350:], flush=True)
        raise RuntimeError("unexpected command result")
    return p.stdout


def cli(*args, code=0):
    return json.loads(run("-m", "deploykit", *args, "--json", code=code))


def database(engine, host):
    os.environ.update(
        DB=host,
        DEPLOYKIT_DB_NAME="fixture",
        DEPLOYKIT_DB_HOST=host,
        DEPLOYKIT_DB_CA=("/mysql-trust/" if host == "mysql" else "/trust/")
        + host
        + ".pem",
    )
    config = yaml.safe_load(Path("deploykit.yml").read_text())
    config["database"]["engine"] = engine
    Path("deploykit.yml").write_text(yaml.safe_dump(config))
    run("manage.py", "migrate", "--noinput")
    result = cli("database", "test")
    assert all(i["status"] == "PASS" for i in result["checks"]), result

    def sql(stmt):
        return run(
            "manage.py",
            "shell",
            "-c",
            f"from django.db import connection; c=connection.cursor(); c.execute({stmt!r}); print(c.fetchone() if c.description else 'ok')",
        )

    sql("CREATE TABLE example (id INTEGER PRIMARY KEY)")
    sql("INSERT INTO example VALUES (421)")
    trusted = os.environ["DEPLOYKIT_DB_CA"]
    os.environ["DEPLOYKIT_DB_CA"] = (
        "/mysql-trust/mysql.pem" if host != "mysql" else "/trust/pg.pem"
    )
    cli("database", "backup", "--confirm", "BACKUP", code=2)
    os.environ["DEPLOYKIT_DB_CA"] = trusted
    row = cli("database", "backup", "--confirm", "BACKUP")
    path = Path(".deploykit", row["file"])
    assert path.stat().st_size > 0 and path.stat().st_mode & 0o077 == 0
    sql("UPDATE example SET id=422")
    args = [
        "database",
        "restore",
        "--id",
        row["id"],
        "--target",
        "fixture",
        "--confirm",
        "RESTORE-DB",
    ]
    os.environ["DEPLOYKIT_DB_HOST"] = "different"
    cli(*args, code=2)
    os.environ["DEPLOYKIT_DB_HOST"] = host
    raw = path.read_bytes()
    path.write_bytes(raw + b"corruption")
    cli(*args, code=2)
    assert "(422,)" in sql("SELECT id FROM example")
    path.write_bytes(raw)
    cli(*args)
    assert "(421,)" in sql("SELECT id FROM example")
    print(engine, "restore, endpoint and corruption checks passed", flush=True)


class Inbox:
    def __init__(self):
        self.received = []

    async def handle_DATA(self, server, session, envelope):
        self.received.append(envelope.rcpt_tos)
        return "250 accepted"


def smtp():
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
            "subjectAltName=IP:127.0.0.1",
            "-out",
            "cert.pem",
            "-keyout",
            "key.pem",
        ],
        check=True,
        stderr=subprocess.PIPE,
        timeout=30,
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain("cert.pem", "key.pem")

    def auth(server, session, envelope, mechanism, data):
        assert session.ssl or server.transport.get_extra_info("ssl_object")
        return AuthResult(
            success=data.login == b"fixture"
            and data.password == os.environ["DK_PASS"].encode(),
            handled=False,
        )

    for mode in ("tls", "ssl"):
        inbox = Inbox()
        opts = (
            {"tls_context": ctx, "require_starttls": True}
            if mode == "tls"
            # On this listener the transport itself requires TLS before SMTP.
            else {"ssl_context": ctx, "auth_require_tls": False}
        )
        controller = Controller(
            inbox,
            hostname="127.0.0.1",
            port=8025,
            auth_required=True,
            authenticator=auth,
            **opts,
        )
        controller.start()
        try:
            os.environ.update(
                MODE=mode,
                SSL_CERT_FILE=str(Path("cert.pem").resolve()),
                SMTP_PASSWORD="incorrect",
            )
            args = ["email", "diagnose", "--live", "--online"]
            trusted = os.environ.pop("SSL_CERT_FILE")
            untrusted = cli(*args, code=1)
            assert any(
                "certificate verification failed" in i["solution"]
                for i in untrusted["checks"]
            )
            os.environ["SSL_CERT_FILE"] = trusted
            bad = cli(*args, code=1)
            assert any("SMTP login rejected" in i["solution"] for i in bad["checks"]), (
                bad
            )
            assert any(
                i["id"] == "email.authentication" and i["status"] == "FAILED"
                for i in bad["checks"]
            )
            os.environ["SMTP_PASSWORD"] = os.environ["DK_PASS"]
            cli(*args)
            send = ["email", "test", "--recipient", "operator@example.invalid"]
            cli(*send, "--yes", code=2)
            cli(*send, "--dry-run")
            assert not inbox.received
            assert cli(*send, "--confirm", "SEND")["accepted"]
            assert inbox.received == [["operator@example.invalid"]]
            print(
                mode, "authentication, refusal, dry run and delivery passed", flush=True
            )
        finally:
            controller.stop()


def tasks():
    from celery import Celery
    from celery.contrib.testing.worker import start_worker

    app = Celery("demo", broker="redis://cache:6379/0", backend="redis://cache:6379/1")

    @app.task
    def double(n):
        return n * 2

    with start_worker(app, perform_ping_check=False, pool="solo"):
        assert double.delay(21).get(timeout=10) == 42
        import time

        from celery.beat import PersistentScheduler

        # Use a registered worker task to prove the scheduler delivered via Redis.
        app.conf.beat_schedule = {
            "periodic": {
                "task": double.name,
                "args": (13,),
                "schedule": 1.0,
                "options": {"task_id": "fixture-periodic"},
            }
        }
        scheduler = PersistentScheduler(
            app=app, schedule_filename="beat-state", max_interval=1
        )
        try:
            deadline = time.monotonic() + 15
            result = app.AsyncResult("fixture-periodic")
            while not result.ready() and time.monotonic() < deadline:
                time.sleep(max(0.05, min(0.5, scheduler.tick())))
            assert result.get(timeout=3) == 26
        finally:
            scheduler.close()
    print("Redis, Celery worker and Beat scheduler passed", flush=True)


def main():
    os.umask(0o077)
    os.chdir(
        shutil.copytree(
            "/repo/demo",
            Path(tempfile.mkdtemp()) / "demo",
            ignore=shutil.ignore_patterns("__pycache__", "*.sqlite3", ".env*"),
        )
    )
    os.environ.update(DJANGO_SECRET_KEY=secrets.token_hex(50), DB="pg", MODE="tls")
    Path("/tmp/.pgpass").write_text(
        "pg:5432:fixture:fixture:" + os.environ["DK_PASS"] + "\n"
    )
    Path("/tmp/.my.cnf").write_text(
        "[client]\nuser=fixture\npassword=" + os.environ["DK_PASS"] + "\n"
    )
    os.environ.update(PGUSER="fixture", PGPASSFILE="/tmp/.pgpass")
    with Path("demo/settings.py").open("a") as f:
        f.write("""
DATABASES={"default":{"ENGINE":"django.db.backends."+("postgresql" if os.environ["DB"]=="pg" else "mysql"),"NAME":"fixture","USER":"fixture","PASSWORD":os.environ["DK_PASS"],"HOST":os.environ["DB"]}}
DATABASES["default"]["OPTIONS"]=({"sslmode":"verify-full","sslrootcert":"/trust/pg.pem"} if os.environ["DB"]=="pg" else {"ssl":{"ca":("/mysql-trust/" if os.environ["DB"]=="mysql" else "/trust/")+os.environ["DB"]+".pem"}})
EMAIL_HOST="127.0.0.1"
EMAIL_PORT=8025
EMAIL_HOST_USER="fixture"
EMAIL_HOST_PASSWORD=os.getenv("SMTP_PASSWORD","")
EMAIL_USE_TLS=os.environ["MODE"]=="tls"
EMAIL_USE_SSL=not EMAIL_USE_TLS
DEFAULT_FROM_EMAIL="sender@example.invalid"
""")
    cli("init", "--target", "docker")
    if "--mail" in sys.argv:
        smtp()
        from ssh_fixture import check_trust

        check_trust()
        return
    for engine, host in [
        ("mariadb", "maria"),
        ("postgresql", "pg"),
        ("mysql", "mysql"),
    ]:
        database(engine, host)
    smtp()
    tasks()
    from ssh_fixture import check_trust

    check_trust()


if __name__ == "__main__":
    main()
