import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx

from .config import Config, Project, environment, local, run


@dataclass
class Result:
    id: str
    title: str
    category: str
    severity: str
    status: str
    explanation: str
    evidence: Any
    solution: str
    automatic: bool
    duration_ms: float


class ProbeError(RuntimeError):
    """Only fixed, non-sensitive text can cross the subprocess boundary."""


SMTP_ERRORS = {
    21: "SMTP login rejected. Verify the username and application password.",
    22: "SMTP certificate verification failed. Check the hostname and trusted chain.",
    23: "Required SMTP capability unavailable. Check STARTTLS and authentication support.",
    24: "Recipient refused. Check the address and relay policy.",
    25: "Network connection failed. Check DNS, port and timeouts.",
}


def runtime(c: Config, *args: str):
    if not isinstance(c.project, Project):
        raise ValueError()
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": c.project.settings_module,
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    p = subprocess.run(
        [sys.executable, "-I", str(Path(__file__).with_name("probe.py")), *args],
        env=env,
        capture_output=True,
        timeout=c.healthcheck.timeout,
    )
    if p.returncode:
        if args[0] == "smtp" and p.returncode in SMTP_ERRORS:
            raise ProbeError(SMTP_ERRORS[p.returncode])
        raise RuntimeError()
    return json.loads(p.stdout.splitlines()[-1])


def certificate(domain, timeout):
    with (
        socket.create_connection((domain, 443), timeout) as sock,
        ssl.create_default_context().wrap_socket(sock, server_hostname=domain) as tls,
    ):
        cert: Any = tls.getpeercert()
        return dict(
            issuer=cert["issuer"],
            start=cert["notBefore"],
            end=cert["notAfter"],
            verified=True,
            days_left=int(
                (ssl.cert_time_to_seconds(cert["notAfter"]) - time.time()) / 86400
            ),
        )


def http(c, path, trace=False):
    url = (
        ("https" if c.security.enforce_https else "http")
        + "://"
        + c.deployment.domain
        + path
    )
    with httpx.Client(
        timeout=c.healthcheck.timeout, follow_redirects=False, trust_env=False
    ) as client:
        seen = set()
        chain = []
        revision = (
            c.healthcheck.expected_revision if path == c.healthcheck.path else None
        )
        while True:
            if url in seen:
                raise httpx.TooManyRedirects("redirect loop")
            seen.add(url)
            with client.stream("GET", url) as r:
                chain.append(r.status_code)
                if not trace or not r.is_redirect or "location" not in r.headers:
                    break
                if len(chain) > 5:
                    raise httpx.TooManyRedirects("redirect limit")
                target = httpx.URL(url).join(r.headers["location"])
                if (
                    target.host != c.deployment.domain
                    or target.port is not None
                    or target.userinfo
                    or target.scheme != "https"
                ):
                    break
                url = str(target)
        return dict(
            status=chain[0],
            chain=chain,
            revision_ok=revision is None
            or r.headers.get("x-deploykit-revision") == revision,
            headers=[
                k
                for k in (
                    "strict-transport-security",
                    "x-content-type-options",
                    "x-frame-options",
                    "content-security-policy",
                )
                if k in r.headers
            ],
        )


categories = (
    "environment",
    "django",
    "static",
    "media",
    "database",
    "email",
    "network",
    "hosting",
    "security",
)


def requirements():
    """Evaluate installed versions without running pip or resolving URLs."""
    from importlib.metadata import PackageNotFoundError, version

    from packaging.requirements import InvalidRequirement, Requirement

    missing = []
    for n, raw in enumerate(
        local("requirements.txt").read_text("utf8").splitlines(), 1
    ):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            req = Requirement(line.split(" #", 1)[0])
            if req.marker and not req.marker.evaluate():
                continue
            if req.url:
                missing.append(f"manual review line {n}")
            elif not req.specifier.contains(version(req.name), prereleases=True):
                missing.append(req.name)
        except PackageNotFoundError:
            missing.append(req.name)
        except (InvalidRequirement, ValueError):
            missing.append(f"manual review line {n}")
    return missing


def diagnose(c: Config, category="", live=False, online=False):
    valid = (
        categories
        if isinstance(c.project, Project)
        else ("environment", "network", "hosting", "security", c.project.framework)
    )
    if category and category not in valid:
        raise ValueError("category")
    rows = []
    p = c.project
    d = c.deployment

    def add(key, fn, solution, warning=False, enabled=True, ok=bool, auto=False):
        cat, title = key.split(".", 1)
        if category and category != cat:
            return
        start = time.perf_counter()
        evidence: Any = "Enable --live or --online, or install the optional tool"
        status = "SKIPPED"
        if enabled:
            try:
                evidence = fn()
                good = ok(evidence)
            except Exception as exc:
                if isinstance(exc, ProbeError):
                    solution = str(exc)
                evidence = type(exc).__name__
                good = False
            status = "PASS" if good else "WARNING" if warning else "FAILED"
        failed = status in ("WARNING", "FAILED")
        rows.append(
            asdict(
                Result(
                    key,
                    title.replace("_", " ").capitalize(),
                    cat,
                    "high"
                    if status == "FAILED"
                    else "medium"
                    if status == "WARNING"
                    else "info",
                    status,
                    solution.split(". ")[0] if failed else status,
                    evidence,
                    solution if failed else "",
                    auto and failed,
                    round((time.perf_counter() - start) * 1000, 2),
                )
            )
        )

    if not isinstance(p, Project):
        from .web import check_web

        check_web(c, add, live)
    else:
        add(
            "environment.python",
            lambda: sys.version.split()[0],
            "Interpreter mismatch. Activate configured Python",
            ok=lambda v: v.startswith(p.python_version + "."),
        )
        add(
            "environment.virtualenv",
            lambda: sys.prefix != sys.base_prefix,
            "Isolated interpreter not detected. Activate the app venv",
            True,
        )
        add(
            "environment.disk",
            lambda: shutil.disk_usage(".").free,
            "Less than 100 MiB free. Free disk space",
            ok=lambda x: x > 104857600,
        )
        add(
            "environment.access",
            lambda: os.access(".", os.R_OK | os.W_OK),
            "Project inaccessible. Check ownership",
        )
        add(
            "environment.variables",
            lambda: [k for k, v in environment(c).items() if v == "missing"],
            "Variables missing. Supply required values",
            ok=lambda x: not x,
        )
        add(
            "environment.requirements",
            requirements,
            "Missing or incompatible packages. Review unparsed lines and install trusted requirements",
            enabled=Path("requirements.txt").is_file(),
            ok=lambda v: not v,
        )
        add(
            "environment.dependencies",
            lambda: run(sys.executable, "-m", "pip", "check") is not None,
            "Dependency conflicts. Review pip check",
        )
        from importlib.util import find_spec

        add(
            "django.installed",
            lambda: find_spec("django") is not None,
            "Django missing. Install project dependencies",
        )
        drivers = {
            "mysql": ["MySQLdb"],
            "mariadb": ["MySQLdb"],
            "postgresql": ["psycopg", "psycopg2"],
        }.get(c.database.engine, ["sqlite3"])
        add(
            "database.driver",
            lambda: any(find_spec(driver) for driver in drivers),
            "Driver unavailable. Install " + " or ".join(drivers),
        )
        for key, name in [
            ("manage", "manage.py"),
            ("settings", p.settings_module.replace(".", "/") + ".py"),
            ("wsgi", p.wsgi_module.replace(".", "/") + ".py"),
            ("asgi", (p.asgi_module or "").replace(".", "/") + ".py"),
        ]:
            add(
                "django." + key,
                lambda: (
                    local(name).is_file() or local(name[:-3] + "/__init__.py").exists()
                ),
                "Module missing. Check project layout",
                enabled=key != "asgi" or bool(p.asgi_module),
            )
        add(
            "django.startup",
            lambda: runtime(
                c, "startup", p.wsgi_module, *([p.asgi_module] if p.asgi_module else [])
            ),
            "Startup failed. Check Django imports and dependencies",
            enabled=live,
        )
        for key, args in [
            ("django.system", ["check"]),
            ("security.deploy", ["check", "--deploy", "--fail-level", "WARNING"]),
        ]:
            add(
                key,
                lambda: (
                    run(
                        sys.executable,
                        "manage.py",
                        *args,
                        "--settings",
                        p.settings_module,
                    )
                    is not None
                ),
                "Django check failed. Review manage.py check --deploy",
                enabled=live,
            )
        for key, f in [("static", c.static), ("media", c.media)]:
            root = local(f.root)
            add(
                key + ".directory",
                root.is_dir,
                "Directory missing. Run deploykit fix --" + key,
                auto=True,
            )
            add(
                key + ".access",
                lambda: os.access(root, os.R_OK | os.W_OK | os.X_OK),
                "Directory inaccessible. Check app owner and group",
                enabled=root.exists(),
            )
            if key == "static":
                add(
                    "static.assets",
                    lambda: any(x.suffix in (".css", ".js") for x in root.rglob("*")),
                    "No CSS or JS found. Review collectstatic and STORAGES",
                    True,
                )
                sample = next(
                    (
                        x
                        for x in root.rglob("*")
                        if x.suffix in (".css", ".js") and x.is_file()
                    ),
                    None,
                )
                from urllib.parse import quote

                add(
                    "static.http",
                    lambda: http(
                        c, f.url + quote(Path(str(sample)).relative_to(root).as_posix())
                    ),
                    "File unavailable. Align URL and server alias",
                    enabled=online and sample is not None,
                    ok=lambda r: r["status"] == 200,
                )
            else:
                add(
                    "media.private",
                    lambda: not (root / "private").exists(),
                    "Private uploads under public root. Move behind authorized views",
                )
                add(
                    "media.http",
                    lambda: http(c, f.url + "deploykit-public.txt"),
                    "Public marker unavailable. Review alias and permissions",
                    True,
                    online and (root / "deploykit-public.txt").exists(),
                    lambda r: r["status"] == 200,
                )
        add(
            "database.connection",
            lambda: runtime(c, "db"),
            "Database unavailable. Check driver, credentials, version and timeout",
            enabled=live,
        )
        add(
            "database.migrations",
            lambda: runtime(c, "pending"),
            "Migrations pending or unreadable. Inspect migrate --plan",
            True,
            live,
            lambda v: not v,
        )
        info = {}
        if live and category in ("", "security", "static", "media", "email"):
            try:
                info = runtime(
                    c,
                    "info",
                    d.domain,
                    c.static.url,
                    c.static.root,
                    c.media.url,
                    c.media.root,
                )
            except Exception:
                pass
        for cat, keys in {
            "security": "debug key hosts csrf cookies https",
            "static": "static dirs storage white",
            "media": "media",
            "email": "tls sender",
        }.items():
            for k in keys.split():
                add(
                    cat + "." + k,
                    lambda: info.get(k),
                    "Unsafe or unreadable setting. Review Django "
                    + k
                    + " configuration",
                    enabled=live,
                    ok=lambda v: v is (k != "debug"),
                )
        add(
            "email.dns",
            lambda: bool(socket.getaddrinfo(info["smtp"], info["port"])),
            "SMTP host unresolved. Check EMAIL_HOST",
            enabled=live and online,
        )

        def smtp_port():
            with socket.create_connection(
                (info["smtp"], info["port"]), c.healthcheck.timeout
            ):
                return True

        add(
            "email.port",
            smtp_port,
            "Cannot connect. Check SMTP port and outbound firewall rules",
            enabled=live and online,
        )
        add(
            "email.authentication",
            lambda: runtime(c, "smtp"),
            "SMTP failure. Check port, credentials and exactly one TLS mode",
            enabled=live and online,
        )
    add(
        "network.dns",
        lambda: bool(socket.getaddrinfo(d.domain, 443)),
        "Domain unresolved. Check DNS records",
        enabled=online,
    )
    add(
        "network.certificate",
        lambda: certificate(d.domain, c.healthcheck.timeout),
        "TLS validation failed. Check chain, expiry and hostname",
        enabled=online,
    )
    add(
        "network.health",
        lambda: http(c, c.healthcheck.path, True),
        "Health endpoint unavailable, redirected or stale. Check route, proxy and revision",
        enabled=online,
        ok=lambda r: r["status"] == 200 and r["revision_ok"],
    )
    add(
        "security.headers",
        lambda: http(c, c.healthcheck.path)["headers"],
        "Missing response headers. Configure HSTS and framing policy",
        True,
        online,
        lambda v: len(v) >= 3,
    )
    add(
        "security.env",
        lambda: (
            not Path(".env").exists()
            or (os.name != "posix" or Path(".env").stat().st_mode & 0o077 == 0)
        ),
        "Environment file accessible. Restrict permissions",
        auto=True,
    )
    add(
        "security.public_env",
        lambda: (
            not any(
                local(folder + "/.env").exists()
                for folder in (c.static.root, c.media.root, "public_html", "public")
            )
        ),
        "Possible public .env file. Remove it from public roots and rotate credentials",
    )
    add(
        "security.tracked",
        lambda: not run("git", "ls-files", ".env", "*.key", "*.pem"),
        "Possible tracked credentials. Remove and rotate",
        enabled=Path(".git").exists(),
    )
    if not isinstance(p, Project):
        return rows
    add(
        "security.audit",
        lambda: run("pip-audit", "--local", timeout=120) is not None,
        "Review package advisories with pip-audit",
        enabled=online and bool(shutil.which("pip-audit")),
    )
    if d.provider == "cpanel":
        add(
            "hosting.passenger",
            lambda: (
                local("passenger_wsgi.py").is_file()
                and p.wsgi_module in local("passenger_wsgi.py").read_text()
            ),
            "Passenger entry missing or different. Review generate passenger",
            auto=not Path("passenger_wsgi.py").exists(),
        )
    else:
        for tool in (
            ["docker"] if d.provider == "docker" else ["gunicorn", "systemctl", "nginx"]
        ):
            add(
                "hosting." + tool,
                lambda: bool(shutil.which(tool)),
                "Executable missing. Install " + tool,
            )
        if d.provider == "vps":
            add(
                "hosting.nginx_config",
                lambda: run("nginx", "-t") is not None,
                "Nginx validation failed. Check syntax and permissions",
                enabled=live,
            )
            add(
                "hosting.service",
                lambda: run("systemctl", "is-active", p.name),
                "Service inactive. Check journalctl",
                enabled=live,
            )
    return rows
