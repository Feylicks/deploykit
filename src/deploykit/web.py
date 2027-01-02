"""Manifest discovery and operational checks for npm and Laravel."""

import json
import os
import re
import shutil
from pathlib import Path

from dotenv import dotenv_values

from .config import (
    Config,
    Database,
    Deployment,
    Health,
    Provider,
    Static,
    WebProject,
    environment,
    local,
    run,
)


def manifest(file):
    path = local(file)
    if not path.is_file() or path.stat().st_size > 1048576:
        raise ValueError()
    data = json.loads(path.read_text("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError()
    return data


def detect_web(provider: Provider, domain: str, framework: str):
    laravel = framework == "laravel"
    data = manifest("composer.json" if laravel else "package.json")
    if laravel and (
        not local("artisan").is_file()
        or "laravel/framework" not in data.get("require", {})
    ):
        raise ValueError()
    name = re.sub("[^a-z0-9_-]", "-", Path.cwd().name.lower()).strip("-_") or "app"
    project = WebProject.model_validate(dict(name=name, framework=framework))
    c = Config(
        project=project,
        deployment=Deployment(provider=provider, domain=domain),
        healthcheck=Health(path="/up" if laravel else "/health/"),
        required=["APP_KEY", "APP_ENV", "APP_DEBUG"] if laravel else ["NODE_ENV"],
        static=Static(url="/static/", root="staticfiles", collect=False),
    )
    if laravel:
        engine = dotenv_values(local(".env"), interpolate=False).get("DB_CONNECTION")
        if engine in ("mysql", "mariadb", "pgsql", "sqlite"):
            c.database = Database.model_validate(
                {
                    "engine": {"pgsql": "postgresql", "sqlite": "sqlite3"}.get(
                        engine, engine
                    )
                }
            )
    return c, dict(
        framework=framework,
        lock=local("composer.lock" if laravel else "package-lock.json").is_file(),
        runtime=bool(shutil.which("php" if laravel else "node")),
    )


def entry(laravel):
    m = manifest("composer.json" if laravel else "package.json")
    if laravel:
        return (
            "laravel/framework" in m.get("require", {})
            and local("artisan").is_file()
            and local("public/index.php").is_file()
        )
    cmd = m.get("scripts", {}).get("start")
    return isinstance(cmd, str) and bool(cmd.strip())


def production(c):
    vals = dotenv_values(local(".env"), interpolate=False)
    if c.project.framework == "nodejs":
        return vals.get("NODE_ENV") == "production"
    return (
        vals.get("APP_ENV") == "production"
        and vals.get("APP_DEBUG") in ("false", "0")
        and bool(vals.get("APP_KEY"))
    )


def check_web(c, add, live):
    laravel = c.project.framework == "laravel"
    add(
        c.project.framework + ".entry",
        lambda: entry(laravel),
        "Application entry missing. Check npm start or Laravel Artisan and public/index.php",
    )
    lock = "composer.lock" if laravel else "package-lock.json"
    add(
        "environment.lock",
        lambda: local(lock).is_file(),
        "Lock file missing. Commit " + lock,
    )
    for tool in ("php", "composer") if laravel else ("node", "npm"):
        add(
            "environment." + tool,
            lambda: bool(shutil.which(tool)),
            "Install " + tool + " for host operations",
            True,
        )
    add(
        "environment.variables",
        lambda: [k for k, v in environment(c).items() if v == "missing"],
        "Set required environment variables",
        ok=lambda v: not v,
    )
    add(
        "security.production",
        lambda: production(c),
        "Check .env for NODE_ENV=production or APP_ENV=production, APP_DEBUG=false and APP_KEY",
        enabled=c.deployment.environment == "production",
    )
    if laravel:
        for directory in ("storage", "bootstrap/cache"):
            add(
                "laravel." + directory.replace("/", "_"),
                lambda: local(directory).is_dir() and os.access(directory, os.W_OK),
                "Check writable directory " + directory,
            )
        add(
            "laravel.startup",
            lambda: run("php", "artisan", "--version", timeout=15).startswith(
                "Laravel"
            ),
            "Install Composer dependencies and verify Artisan",
            enabled=live,
        )
    else:
        add(
            "nodejs.dependencies",
            lambda: run("npm", "ls", "--omit=dev", "--depth=0", timeout=30) is not None,
            "Review npm ci and dependencies",
            enabled=live,
        )
    if c.deployment.provider != "docker":
        panel = c.deployment.provider == "cpanel"
        account = c.deployment.cpanel_user if panel else c.project.name
        add(
            "hosting.account",
            lambda: account and account not in ("root", "daemon", "nobody"),
            "Select an unprivileged account",
        )
        add(
            "hosting.path",
            lambda: (
                Path.cwd()
                == (
                    Path("/home") / str(account) / "app"
                    if panel
                    else Path("/srv") / str(account)
                )
            ),
            "Verify the direct deployment path",
        )
        if panel and not laravel:
            add(
                "hosting.passenger",
                lambda: c.deployment.passenger_touch and local("server.cjs").is_file(),
                "Confirm Passenger restart and server.cjs",
            )
        return
    add(
        "hosting.docker",
        lambda: bool(shutil.which("docker")),
        "Install Docker Compose",
        enabled=c.deployment.provider == "docker",
    )
