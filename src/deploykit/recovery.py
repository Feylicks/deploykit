import difflib
import json
import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import local, run
from .generators import digest, names, render


def state():
    root = local(".deploykit")
    root.mkdir(mode=0o700, exist_ok=True)
    if os.name == "posix" and (
        root.stat().st_mode & 0o077 or root.stat().st_uid != getattr(os, "getuid")()
    ):
        raise PermissionError()
    return root


@contextmanager
def private_file(path: Path):
    """Publish a completed file only after successful writes and fsync."""
    tmp = path.with_name(".dk-" + uuid.uuid4().hex)
    with os.fdopen(
        os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
    ) as stream:
        try:
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            tmp.replace(path)
        finally:
            stream.close()
            tmp.unlink(missing_ok=True)


def record(c, kind, **data):
    root = state()
    uid = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        + "-"
        + uuid.uuid4().hex[:8]
    )
    try:
        commit = run("git", "rev-parse", "HEAD")
    except (RuntimeError, OSError):
        commit = None
    row = dict(
        id=uid,
        kind=kind,
        time=datetime.now(timezone.utc).isoformat(),
        commit=commit,
        provider=c.deployment.provider,
        version=c.version,
        **data,
    )
    with private_file(root / (uid + ".json")) as f:
        f.write(json.dumps(row).encode())
    return row


def records():
    if local(".deploykit").exists():
        state()
    return [
        json.loads(local(p.as_posix()).read_text("utf8"))
        for p in sorted(local(".deploykit").glob("*.json"), reverse=True)
    ]


def snapshot(c, files):
    content = {}
    for name in files:
        path = local(name)
        content[name] = path.read_bytes().hex() if path.exists() else None
    return record(
        c,
        "backup",
        files=content,
        checksum=digest(json.dumps(content, sort_keys=True).encode()),
    )["id"]


def verified(row):
    if (
        row["kind"] != "backup"
        or digest(json.dumps(row["files"], sort_keys=True).encode()) != row["checksum"]
    ):
        raise ValueError("checksum mismatch")
    return row["files"]


def restore(c, row, approve, config):
    files = verified(row)
    if not set(files) <= set(names.values()) | {config}:
        raise ValueError()
    changes = {k: "restore" if v is not None else "remove" for k, v in files.items()}
    for k in files:
        local(k)
    for v in files.values():
        if v is not None:
            bytes.fromhex(v)
    if approve(changes, "RESTORE"):
        before = snapshot(c, files)
        for k, v in files.items():
            path = local(k)
            if v is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with private_file(path) as f:
                    f.write(bytes.fromhex(v))
        return record(c, "restore", backup=before, changed=changes)
    return changes


def repair(c, selected, approve):
    plan = {}
    writes = {}
    for k in ("static", "media"):
        if k in selected and not local(getattr(c, k).root).exists():
            plan[getattr(c, k).root] = "create directory with owner access"
    if (
        "passenger" in selected
        and c.deployment.provider == "cpanel"
        and not local(names["passenger"]).exists()
    ):
        data = render(c, "passenger")
        writes[names["passenger"]] = data
        plan[names["passenger"]] = "".join(
            difflib.unified_diff(
                [], data.splitlines(True), "/dev/null", names["passenger"]
            )
        )
    env = local(".env")
    if (
        ("permissions" in selected or "security" in selected)
        and os.name == "posix"
        and env.is_file()
        and env.stat().st_mode & 0o077
        and env.stat().st_nlink == 1
    ):
        plan[".env"] = "restrict exposed file to 0600"
    notes = {
        k: v
        for k, v in {
            "smtp": "Review EMAIL_HOST, credentials and TLS. Run email diagnose --live --online.",
            "database": "Check grants and driver, then database test --live.",
            "security": "Inspect security check --live, rotate exposed secrets and review cookies.",
        }.items()
        if k in selected
    }
    if plan and approve(plan, "FIX"):
        uid = snapshot(c, writes)
        for name in plan:
            path = local(name)
            if name in writes:
                with path.open("x", encoding="utf8") as f:
                    f.write(writes[name])
                if path.read_text("utf8") != writes[name]:
                    raise IOError()
            elif name == ".env":
                path.chmod(0o600)
                if path.stat().st_mode & 0o077:
                    raise PermissionError()
            else:
                path.mkdir(mode=0o750)
                if not path.is_dir():
                    raise IOError()
        return record(c, "repair", changed=plan, backup=uid, manual=notes)
    return dict(plan=plan, manual=notes)
