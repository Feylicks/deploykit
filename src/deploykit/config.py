import ast
import os
import re
import shutil
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Annotated, Literal

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, model_validator

Provider = Literal["cpanel", "docker", "vps"]
Module = Annotated[str, Field(pattern=r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)*$")]
Slug = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")]
Route = Annotated[str, Field(pattern=r"^/[\w/-]*$")]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Project(Model):
    name: Slug
    framework: Literal["django"] = "django"
    python_version: str = Field(pattern=r"^3\.(1[1-9]|[2-9]\d)$")
    settings_module: Module
    manage_py: Literal["manage.py"] = "manage.py"
    wsgi_module: Module
    asgi_module: Module | None = None
    docker_packages: list[
        Annotated[str, Field(pattern=r"^[a-zA-Z_][a-zA-Z_0-9]*$")]
    ] = []


class WebProject(Model):
    name: Slug
    framework: Literal["nodejs", "laravel"]


class Deployment(Model):
    provider: Provider
    domain: str = Field(
        pattern=r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$"
    )
    environment: Literal["production", "development"] = "production"
    passenger_touch: bool = False
    apache_indexes: bool = False
    cpanel_user: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")] | None = None


class Database(Model):
    engine: Literal["sqlite3", "sqlite", "postgresql", "mysql", "mariadb"] = "sqlite3"


class Files(Model):
    url: Route
    root: Slug


class Static(Files):
    collect: bool = True


class Security(Model):
    enforce_https: bool = True
    debug: bool = False


class Backup(Model):
    enabled: bool = True
    retention: int = Field(default=7, ge=1)


class Health(Model):
    path: Route = "/health/"
    timeout: int = Field(default=10, ge=1, le=60)
    expected_revision: Slug | None = None


class Config(Model):
    version: Literal[1] = 1
    project: Project | WebProject
    deployment: Deployment
    database: Database = Database()
    static: Static = Static(url="/static/", root="staticfiles")
    media: Files = Files(url="/media/", root="media")
    security: Security = Security()
    backup: Backup = Backup()
    healthcheck: Health = Health()
    required: list[Annotated[str, Field(pattern=r"^[A-Z_][A-Z_0-9]*$")]] = []

    @model_validator(mode="after")
    def separate(self):
        if (
            isinstance(self.project, WebProject)
            and self.deployment.provider != "docker"
        ):
            raise ValueError("Node.js and Laravel require Docker")
        roots = {self.static.root.lower(), self.media.root.lower()}
        packages = (
            {pkg.lower() for pkg in self.project.docker_packages}
            if isinstance(self.project, Project)
            else set()
        )
        if packages & (
            roots
            | {
                "data",
                "env",
                "venv",
                "private",
                "uploads",
                "secrets",
                "tests",
                "backups",
            }
        ):
            raise ValueError("unsafe package")
        if len(roots) != 2 or roots.intersection(
            {
                "src",
                "venv",
                "tmp",
                "public",
                "public_html",
                "data",
                "env",
                "node_modules",
                self.project.settings_module.split(".")[0].lower()
                if isinstance(self.project, Project)
                else "vendor",
            }
        ):
            raise ValueError("unsafe roots")
        for a, b in [(self.static, self.media), (self.media, self.static)]:
            if (
                not a.url.endswith("/")
                or a.url.startswith("//")
                or b.url.startswith(a.url)
            ):
                raise ValueError("distinct local prefixes required")
        if any(
            self.healthcheck.path.startswith(f.url) for f in (self.static, self.media)
        ):
            raise ValueError("health must be served by the application")
        if self.healthcheck.path.startswith("//"):
            raise ValueError("invalid path")
        return self


def local(name: str) -> Path:
    p = Path(name)
    if (
        any(
            part.endswith((" ", "."))
            or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", part)
            for part in p.parts
        )
        or any(ord(ch) < 32 for ch in name)
        or p.anchor
        or p.drive
        or ".." in p.parts
        or "\\" in name
        or ":" in name
        or p.resolve() != Path.cwd() / p
        or any(q.is_symlink() for q in [p, *p.parents])
    ):
        raise ValueError("unsafe path")
    return p


def run(*args: str, timeout: int = 30) -> str:
    r = subprocess.run(
        args, timeout=timeout, capture_output=True, encoding="utf8", errors="replace"
    )
    if r.returncode:
        raise RuntimeError("process failed")
    return r.stdout.strip()


class UniqueLoader(yaml.SafeLoader):
    """Reject ambiguous duplicate keys at every YAML level."""

    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError("duplicate YAML keys")
        return result


def load(path: Path) -> Config:
    if not path.is_file():
        raise FileNotFoundError()
    if path.stat().st_size > 65536:
        raise ValueError("config too large")
    source = path.read_text("utf8")
    if any(
        isinstance(t, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken))
        for t in yaml.scan(source)
    ):
        raise ValueError("anchors unsupported")
    return Config.model_validate(yaml.load(source, Loader=UniqueLoader))


def environment(c: Config) -> dict[str, str]:
    vals = dotenv_values(local(".env"), interpolate=False)
    if isinstance(c.project, WebProject):
        return {
            k: "file" if vals.get(k) else "missing"
            for k in sorted(set(c.required) | set(vals))
            if re.fullmatch("[A-Z_][A-Z_0-9]*", k) and (k in c.required or vals.get(k))
        }
    keys = (
        set(c.required)
        | set(vals)
        | set(dotenv_values(local(".env.example"), interpolate=False))
    )
    return {
        k: "system" if os.getenv(k) else "file" if vals.get(k) else "missing"
        for k in sorted(keys)
        if re.fullmatch("[A-Z_][A-Z_0-9]*", k)
    }


def detect(provider: Provider, domain: str, framework: str = "") -> tuple[Config, dict]:
    if not framework:
        framework = (
            "django"
            if local("manage.py").is_file()
            else "laravel"
            if local("artisan").is_file()
            else "nodejs"
        )
    if framework != "django":
        from .web import detect_web

        return detect_web(provider, domain, framework)
    src = local("manage.py").read_text("utf8")
    match = re.search(r"""DJANGO_SETTINGS_MODULE['"]\s*,\s*['"]([\w.]+)""", src)
    if not match:
        raise ValueError("settings not detected")
    mod = match[1]
    pkg = mod.split(".")[0]
    settings = local(mod.replace(".", "/") + ".py")
    code = settings.read_text("utf8") if settings.exists() else ""
    data = {}
    for node in ast.parse(code).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            val = node.value.right if isinstance(node.value, ast.BinOp) else node.value
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                data[node.targets[0].id] = val.value
    engine = re.search(r"backends\.(sqlite3|postgresql|mysql)", code)
    c = Config(
        project=Project(
            name=re.sub("[^A-Za-z0-9_-]", "-", Path.cwd().name).strip("-_") or "app",
            python_version=f"3.{sys.version_info.minor}",
            settings_module=mod,
            wsgi_module=pkg + ".wsgi",
            asgi_module=pkg + ".asgi" if local(pkg + "/asgi.py").exists() else None,
        ),
        deployment=Deployment(provider=provider, domain=domain),
        database=Database.model_validate(
            {"engine": engine[1] if engine else "sqlite3"}
        ),
        required=sorted(
            set(
                re.findall(
                    r"""(?:getenv\(|environ(?:\.get\(|\[))['"]([A-Z_0-9]+)""", code
                )
            )
        ),
    )
    for key, f in [("STATIC", c.static), ("MEDIA", c.media)]:
        url = data.get(key + "_URL", "")
        root = data.get(key + "_ROOT", "")
        if re.fullmatch(r"/?[\w-]+/", url):
            f.url = "/" + url.strip("/") + "/"
        if re.fullmatch(r"[a-zA-Z0-9][\w-]*", root):
            f.root = root
    try:
        django = version("django")
    except PackageNotFoundError:
        django = None
    try:
        git = (
            "dirty"
            if run(
                "git",
                "-c",
                "core.fsmonitor=false",
                "--no-optional-locks",
                "status",
                "--porcelain",
            )
            else "clean"
        )
    except (RuntimeError, OSError):
        git = "unknown"
    return Config.model_validate(c.model_dump()), dict(
        django=django,
        git=git,
        venv=sys.prefix != sys.base_prefix,
        files=[
            s
            for s in (
                ".env",
                ".venv",
                "requirements.txt",
                "Pipfile",
                "pyproject.toml",
                "poetry.lock",
                "uv.lock",
            )
            if Path(s).exists()
        ],
        database_detected=bool(engine),
        tools=[
            s
            for s in ("docker", "nginx", "systemctl", "gunicorn", "cloudlinux-selector")
            if shutil.which(s)
        ],
    )
