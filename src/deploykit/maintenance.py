import os
import re
import subprocess
from contextlib import nullcontext

from dotenv import dotenv_values

from .config import Config, environment, local, run
from .database import transfer
from .doctor import diagnose, runtime
from .generators import generate, names
from .providers import Direct, Docker, host_for, lock
from .recovery import record, records, repair, restore, snapshot, verified


def redact(line):
    if re.search(
        r"(?i)(password|passwd|token|authorization|cookie|secret|api[_-]?key|bearer|://[^ /]+@|private key|postgres(?:ql)?://|mysql://|mariadb://|redis[s]?://|eyJ[\w-]+\.[\w-]+\.|[?&]\w+=)",
        line,
    ):
        return "[redacted]"
    return re.sub(r"[\x00-\x1f\x7f]", "", line)


def safe_lines(lines):
    in_key = False
    for line in lines:
        if re.search(r"-----BEGIN [^-]*PRIVATE KEY-----", line):
            in_key = True
        if in_key or re.search(r"[A-Za-z0-9+/]{60,}={0,2}\s*$", line):
            yield "[redacted]"
            if "PRIVATE KEY-----" in line and "-----END " in line:
                in_key = False
        else:
            yield redact(line.rstrip())


def logs(host, n, follow):
    if n < 1 or n > 5000:
        raise ValueError()
    args = host.logs(n)
    if follow:
        args.insert(-1, "-f") if args[0] != "journalctl" else args.append("-f")
    if args[0] == "tail":
        local("stderr.log")
    if not follow:
        yield from safe_lines(run(*args, timeout=10).splitlines())
        return
    with subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        errors="replace",
    ) as proc:
        try:
            assert proc.stdout
            yield from safe_lines(proc.stdout)
            if proc.wait(timeout=5):
                raise RuntimeError()
        finally:
            if proc.poll() is None:
                proc.terminate()


def execute(
    c: Config,
    command,
    action,
    approve,
    config,
    uid,
    target,
    recipient,
    live,
    online,
    dry,
):
    host = host_for(c)
    if command == "env":
        if action == "generate":
            return generate(c, "env", dry)
        values = environment(c)
        file_values = dotenv_values(local(".env"), interpolate=False)
        return {
            k: v
            for k, v in values.items()
            if action != "diff"
            or v == "missing"
            or os.getenv(k)
            and k in file_values
            and file_values[k] != os.getenv(k)
        }
    if command == "backup":
        if action == "create":
            files = [config] + [v for v in names.values() if local(v).is_file()]
            return (
                {"backup": snapshot(c, files)}
                if approve(files, "BACKUP")
                else {"files": files}
            )
        rows = [r for r in records() if r["kind"] == "backup"]
        if action == "list":
            return [{"id": r["id"], "files": list(r["files"])} for r in rows]
        if action == "verify":
            for r in rows:
                verified(r)
            return {"verified": len(rows)}
        old = [r["id"] for r in rows[c.backup.retention :]]
        if old and approve(old, "PRUNE"):
            for key in old:
                if not re.fullmatch(r"\d{8}T\d{12}-[0-9a-f]{8}", key):
                    raise ValueError()
                local(".deploykit/" + key + ".json").unlink()
        return {"expired": old}
    if command in ("rollback", "restore"):
        rows = records()
        if not uid:
            raise ValueError()
        row = next(r for r in rows if r["id"] == uid)
        if row["kind"] != "backup":
            row = next(r for r in rows if r["id"] == row["backup"])
        with nullcontext() if dry else lock():
            return restore(c, row, approve, config)
    if command == "database" and action in ("backup", "restore"):
        if action == "restore" and not uid:
            raise ValueError()
        with nullcontext() if dry else lock():
            return transfer(c, uid if action == "restore" else "", target, approve)
    if command == "email" and action == "test":
        if not re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", recipient):
            raise ValueError()
        if approve({"to": recipient}, "SEND"):
            if not runtime(c, "smtp", recipient):
                raise RuntimeError()
            return {"accepted": True}
        return {"to": recipient}
    if action == "fix":
        return repair(c, [command], approve)
    if command == "status":
        history = [r for r in records() if r["kind"] == "deploy"]
        try:
            errors = [
                line for line in logs(host, 30, False) if "error" in line.lower()
            ][-3:]
        except Exception:
            errors = []
        return {
            "latest": history[:1],
            "errors": errors,
            "checks": sum(
                [
                    diagnose(c, k, live, online)
                    for k in (
                        ("network", "database", "hosting")
                        if c.project.framework == "django"
                        else ("network", "hosting", c.project.framework)
                    )
                ],
                [],
            ),
        }
    if command in ("restart", "migrate") or action in ("collect", "provision"):
        label = (action or command).upper()
        plan = {"operation": label, "provider": c.deployment.provider}
        if not approve(plan, label):
            return plan
        with lock():
            if isinstance(host, Direct):
                host.preflight()
            if command == "restart":
                if isinstance(host, Docker):
                    host.compose("restart", "web")
                else:
                    host.restart()
            elif command == "migrate":
                host.manage("migrate", "--noinput")
            elif action == "collect":
                host.manage("collectstatic", "--noinput")
            elif c.deployment.provider == "vps":
                run(
                    "certbot",
                    "certonly",
                    "--webroot",
                    "-w",
                    "/var/www/letsencrypt",
                    "-d",
                    c.deployment.domain,
                    timeout=300,
                )
            else:
                raise ValueError()
            return record(c, "operation", operation=label)
    return diagnose(
        c,
        "network" if command == "ssl" else command,
        live or command == "database" and action == "test",
        online or command == "ssl",
    )
