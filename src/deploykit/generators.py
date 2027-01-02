import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from jinja2 import Environment, PackageLoader, StrictUndefined

from .config import Config, environment, local

templates = Environment(
    loader=PackageLoader("deploykit"),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)
PYTHON_DIGESTS = {
    "3.11": "66efe2080936ef8bc36355278e0df15159d1287a020af34176d0079e9b8d4586",
    "3.12": "3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc",
    "3.13": "2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e",
    "3.14": "9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193",
    "3.15": "13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b",
}
names = {
    "renewal": "deploykit-renewal.sh",
    "fpm": "deploykit-fpm.conf",
    "ignore": ".dockerignore",
    "passenger": "passenger_wsgi.py",
    "env": ".env.example",
    "gitignore": ".gitignore",
    "htaccess": ".htaccess",
    "healthcheck": "healthcheck.py",
    "gunicorn": "gunicorn.conf.py",
    "systemd": "deploykit.service",
    "nginx": "deploykit.conf",
    "nginx-bootstrap": "deploykit-bootstrap.conf",
    "apache": "deploykit-apache.conf",
    "compose": "compose.yaml",
    "docker": "Dockerfile",
    "github-actions": ".github/workflows/django.yml",
}


def render(c: Config, key: str) -> str:
    if key == "renewal" and (
        c.deployment.provider != "vps" or not c.security.enforce_https
    ):
        raise PermissionError()
    if key == "apache" and (
        c.deployment.provider != "cpanel"
        or c.deployment.cpanel_user in (None, "root", "nobody", "daemon")
    ):
        raise PermissionError("confirm the hosting account first")
    if (
        key in ("nginx", "apache")
        and c.deployment.environment == "production"
        and not c.security.enforce_https
    ):
        raise PermissionError("HTTPS required")
    if key == "systemd" and (
        c.project.name == "root"
        or not re.fullmatch("[a-z_][a-z0-9_-]{0,30}", c.project.name)
    ):
        raise ValueError("choose a non-root service account")
    if key not in names:
        raise ValueError("generator")
    if key == "htaccess" and not (
        c.deployment.provider == "cpanel" and c.deployment.apache_indexes
    ):
        raise PermissionError("Apache capability unconfirmed")
    if key == "fpm" and c.project.framework != "laravel":
        raise ValueError()
    if (
        key == "docker"
        and c.project.framework == "django"
        and c.project.python_version not in PYTHON_DIGESTS
    ):
        raise ValueError("No reviewed Python image for this version")
    template = key
    if c.project.framework != "django":
        if key in ("ignore", "docker"):
            template = c.project.framework + "-" + key
        elif key == "systemd" and c.project.framework == "nodejs":
            template = "node-unit"
        elif key in ("apache", "fpm"):
            if c.deployment.provider == "cpanel" and c.deployment.cpanel_user in (
                None,
                "root",
                "daemon",
                "nobody",
            ):
                raise PermissionError()
            if c.deployment.provider != "cpanel" and (
                c.project.name in ("root", "daemon", "nobody")
                or not re.fullmatch("[a-z_][a-z0-9_-]{0,30}", c.project.name)
            ):
                raise ValueError()
        elif key == "compose":
            template = "web-compose"
        elif key not in ("env", "gitignore", "nginx", "nginx-bootstrap", "renewal"):
            raise ValueError("unsupported generator")
    data = templates.get_template(template + ".j2").render(
        c=c,
        p=c.project,
        d=c.deployment,
        keys=sorted(environment(c)),
        python_digests=PYTHON_DIGESTS,
    )
    if names[key].endswith(".py"):
        compile(data, names[key], "exec")
    return data


def generate(c, key, dry):
    path = local(names[key])
    data = render(c, key)
    if key == "docker":
        if local("Dockerfile.dockerignore").exists():
            raise PermissionError("unexpected build override")
        if path.exists() and path.read_text("utf8") != data:
            raise FileExistsError()
        generate(c, "ignore", dry)
    if path.exists():
        if path.read_text("utf8") != data:
            raise FileExistsError()
        return {"unchanged": str(path)}
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(data)
    return {"file": str(path), "preview": data} if dry else {"created": str(path)}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def safe_source(c, path):
    parts = {s.lower() for s in path.parts}
    return (
        not (
            parts
            & {
                c.static.root.lower(),
                c.media.root.lower(),
                "media",
                "uploads",
                "venv",
                "env",
                "node_modules",
                "build",
                "dist",
                "tests",
                "data",
                "backups",
                "secrets",
                "private",
                "__pycache__",
                "migrations_backup",
                "cache",
                "fixtures",
            }
        )
        and not any(
            s.startswith(".") or "secret" in s or "credential" in s or "password" in s
            for s in parts
        )
        and path.suffix.lower() in {".py", ".html", ".css", ".js", ".svg", ".po", ".mo"}
        and not any((p / "pyvenv.cfg").exists() for p in path.parents)
    )


def screen(data: bytes):
    if re.search(
        rb"""(?ix)
       PRIVATE[ ]KEY-----
       |(?:secret[_-]?key|password|passwd|api[_-]?key|token|access_key_id)["']?\s*[:=]\s*["'][^"']+
       |[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@
       |(?:gh[pousr]_|github_pat_|sk-live-|AKIA)[a-zA-Z0-9_-]{12,}
       |Authorization:\s*(?:Basic|Bearer)\s+[A-Za-z0-9._-]+
       """,
        data,
    ):
        raise ValueError("possible secret")


def bundle(c, source, dry):
    if c.project.framework != "django":
        raise ValueError("Django only")
    req = local("requirements.txt").read_bytes()
    screen(req)
    if re.search(rb"://|^\s*-|@", req, re.M):
        raise ValueError("review requirements")
    files = {
        "requirements.txt": req,
        "passenger_wsgi.py": render(c, "passenger").encode(),
        ".env.example": render(c, "env").encode(),
    }
    for name in (
        "deploy.py",
        "restart.py",
        "diagnostics.py",
        "collect_static.py",
        "README.md",
        "CPANEL_SETUP.md",
    ):
        files[name] = (
            templates.get_template(name + ".j2")
            .render(c=c, p=c.project, d=c.deployment)
            .encode()
        )
    if source:
        for path in Path(".").rglob("*"):
            if path.is_file() and safe_source(c, path):
                key = path.as_posix()
                if key in files:
                    continue
                if (
                    any(k.casefold() == key.casefold() for k in files)
                    or path.stat().st_nlink != 1
                ):
                    raise ValueError("ambiguous source path")
                data = local(key).read_bytes()
                screen(data)
                files[key] = data
    manifest = {k: digest(v) for k, v in files.items()}
    files["deployment-manifest.json"] = json.dumps(manifest, indent=2).encode()
    if not dry:
        with ZipFile(local("deployment.zip"), "x", ZIP_DEFLATED) as z:
            for k, v in files.items():
                z.writestr("deployment/" + k, v)
    return {
        "archive": "deployment.zip",
        "source": source,
        "files": list(files),
        "dry_run": dry,
    }
