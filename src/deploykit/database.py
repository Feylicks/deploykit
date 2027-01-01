"""Use native client authentication (pgpass or MySQL option file)."""

import hashlib
import os
import re
import sqlite3
import subprocess

from .config import local
from .recovery import private_file, record, state


def checksum(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def transfer(c, restore_id, target, approve):
    engine = c.database.engine
    name = os.environ.get("DEPLOYKIT_DB_NAME", "")
    if (
        not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name)
        or name in (".", "..")
        or ".." in name
    ):
        raise ValueError("database name")
    sqlite = engine in ("sqlite", "sqlite3")
    if sqlite and (not name.endswith((".db", ".sqlite3")) or not local(name).is_file()):
        raise ValueError()
    if not sqlite and not re.fullmatch("[A-Za-z_][A-Za-z_0-9]*", name):
        raise ValueError()
    host = "local" if sqlite else os.environ.get("DEPLOYKIT_DB_HOST", "127.0.0.1")
    port = (
        0
        if sqlite
        else int(
            os.environ.get(
                "DEPLOYKIT_DB_PORT", "5432" if engine == "postgresql" else "3306"
            )
        )
    )
    if not sqlite and (
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", host) or not 1 <= port <= 65535
    ):
        raise ValueError()
    endpoint = f"{host}:{port}"
    if restore_id:
        if target != name or not re.fullmatch(r"\d{8}T\d{12}-[0-9a-f]{8}", restore_id):
            raise ValueError()
        import json

        state()

        row = json.loads(local(".deploykit/" + restore_id + ".json").read_text())
        if (
            row["kind"] != "database"
            or row["id"] != restore_id
            or not re.fullmatch(r"[a-f0-9]{32}\.dump", row["file"])
            or row["engine"] != engine
            or row["database"] != name
            or row["endpoint"] != endpoint
        ):
            raise ValueError()
        path = local(".deploykit/" + row["file"])
        if path.suffix != ".dump" or checksum(path) != row["checksum"]:
            raise ValueError()
        if not approve(
            {"restore": name, "endpoint": endpoint, "id": restore_id}, "RESTORE-DB"
        ):
            return {"plan": "restore", "target": name}
        recovery_id = transfer(c, "", "", lambda *a: True)["id"]
        if checksum(path) != row["checksum"]:
            raise ValueError()
    else:
        if not approve({"backup": name, "endpoint": endpoint}, "BACKUP"):
            return {"plan": "backup", "target": name}
        import uuid

        path = state() / (uuid.uuid4().hex + ".dump")
    if sqlite:
        if not restore_id:
            path.touch(mode=0o600, exist_ok=False)
        with (
            sqlite3.connect(local(name), timeout=5) as db,
            sqlite3.connect(path, timeout=5) as dump,
        ):
            src, dst = (dump, db) if restore_id else (db, dump)
            if src.execute("pragma quick_check").fetchone() != ("ok",):
                raise ValueError()
            src.backup(dst)
            if dst.execute("pragma quick_check").fetchone() != ("ok",):
                raise ValueError()
        db.close()
        dump.close()
    else:
        postgres = engine == "postgresql"
        if restore_id:
            args = (
                [
                    "pg_restore",
                    "--no-password",
                    "--single-transaction",
                    "--clean",
                    "--if-exists",
                    "-d",
                    name,
                ]
                if postgres
                else [
                    "mariadb" if engine == "mariadb" else "mysql",
                    "--binary-mode",
                    name,
                ]
            )
        else:
            args = (
                ["pg_dump", "--no-password", "-Fc", name]
                if postgres
                else [
                    "mariadb-dump" if engine == "mariadb" else "mysqldump",
                    "--single-transaction",
                    name,
                ]
            )
        args[1:1] = ["--host=" + host, "--port=" + str(port)]
        env = os.environ.copy()
        ca = env.get("DEPLOYKIT_DB_CA")
        if ca or host not in ("localhost", "127.0.0.1"):
            if postgres:
                env["PGSSLMODE"] = "verify-full"
                env["PGGSSENCMODE"] = "disable"
                if ca:
                    env["PGSSLROOTCERT"] = ca
            else:
                args.insert(
                    1,
                    "--ssl-mode=VERIFY_IDENTITY"
                    if engine == "mysql"
                    else "--ssl-verify-server-cert",
                )
                if ca:
                    args.insert(1, "--ssl-ca=" + ca)
        if not postgres:
            args.insert(1, "--protocol=TCP")
        if engine == "mysql" and not restore_id:
            args[1:1] = ["--no-tablespaces", "--set-gtid-purged=OFF"]
        if engine == "mariadb" and not restore_id:
            args.insert(1, "--no-tablespaces")
        with path.open("rb") if restore_id else private_file(path) as f:
            subprocess.run(
                args,
                check=True,
                env=env,
                timeout=600,
                stderr=subprocess.PIPE,
                stdin=f if restore_id else subprocess.DEVNULL,
                stdout=subprocess.DEVNULL if restore_id else f,
            )
            if not restore_id and not f.tell():
                raise ValueError("empty dump")
    return record(
        c,
        "database_restore" if restore_id else "database",
        recovery_backup=recovery_id if restore_id else None,
        database=name,
        endpoint=endpoint,
        engine=engine,
        file=path.name,
        checksum=checksum(path),
    )
