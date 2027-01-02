import os
import shutil
import sys
import time
from abc import ABC, abstractmethod
from contextlib import contextmanager
from pathlib import Path

from .config import Config, Project, environment, local, run
from .doctor import http, runtime
from .generators import bundle, generate, names, render
from .recovery import record, snapshot, state


class Host(ABC):
    files: tuple[str, ...]

    def __init__(self, c: Config, execute=run):
        self.c = c
        self.execute = execute

    def manage(self, *args):
        if not isinstance(self.c.project, Project):
            raise ValueError()
        return self.execute(
            sys.executable,
            "manage.py",
            *args,
            "--settings",
            self.c.project.settings_module,
            timeout=300,
        )

    def security_check(self):
        if self.c.deployment.environment == "production":
            self.manage("check", "--deploy", "--fail-level", "WARNING")

    def prepare(self):
        self.execute(
            sys.executable,
            "-m",
            "pip",
            "install",
            "-r",
            "requirements.txt",
            timeout=600,
        )
        local(self.c.media.root).mkdir(mode=0o750, exist_ok=True)
        self.manage("check")
        self.security_check()
        runtime(self.c, "db")

    def preflight(self):
        if sys.prefix == sys.base_prefix or any(
            not os.getenv(k) for k in self.c.required
        ):
            raise RuntimeError("activate environment")

    @abstractmethod
    def restart(self) -> None: ...
    @abstractmethod
    def logs(self, n: int) -> list[str]: ...


class Passenger(Host):
    files = ("passenger",)

    def preflight(self):
        super().preflight()
        if not self.c.deployment.passenger_touch:
            raise PermissionError("dashboard restart required")

    def restart(self):
        if not self.c.deployment.passenger_touch:
            raise PermissionError()
        local("tmp").mkdir(exist_ok=True)
        local("tmp/restart.txt").touch()

    def logs(self, n):
        return ["tail", "-n", str(n), "stderr.log"]


class VPS(Host):
    files = ("gunicorn", "nginx", "systemd")

    def preflight(self):
        super().preflight()
        if Path.cwd() != Path("/srv") / self.c.project.name or not shutil.which(
            "gunicorn"
        ):
            raise RuntimeError()
        self.execute("nginx", "-t")
        self.execute("systemctl", "cat", self.c.project.name + ".service")

    def restart(self):
        self.execute("systemctl", "restart", self.c.project.name + ".service")

    def logs(self, n):
        return [
            "journalctl",
            "--no-pager",
            "-u",
            self.c.project.name + ".service",
            "-n",
            str(n),
        ]


class Direct(Host):
    """Run trusted code under a pre-provisioned unprivileged application account."""

    def __init__(self, c, execute=run):
        super().__init__(c, execute)
        self.panel = c.deployment.provider == "cpanel"
        self.php = c.project.framework == "laravel"
        self.files = ("apache",) if self.panel else ("nginx",)
        if self.php:
            self.files += ("fpm",)
        elif not self.panel:
            self.files += ("systemd",)

    def verify_account(self):
        if sys.platform == "win32":
            raise PermissionError()
        import getpass

        account = self.c.deployment.cpanel_user if self.panel else self.c.project.name
        if (
            os.name != "posix"
            or not account
            or account in ("root", "nobody", "daemon")
            or getpass.getuser() != account
        ):
            raise PermissionError()
        if (
            os.geteuid() == 0
            or Path.cwd().stat().st_uid != os.geteuid()
            or Path.cwd().owner() != account
        ):
            raise PermissionError()
        root = Path("/home") / account / "app" if self.panel else Path("/srv") / account
        if Path.cwd() != root:
            raise PermissionError()
        path = local(".env")
        env = path.stat()
        if (
            not path.is_file()
            or env.st_mode & 0o077
            or env.st_uid != os.geteuid()
            or env.st_nlink != 1
            or root.stat().st_mode & 0o022
        ):
            raise PermissionError()

    def preflight(self):
        from .web import entry, production

        self.verify_account()
        if "missing" in environment(self.c).values():
            raise PermissionError()
        if not entry(self.php) or (
            self.c.deployment.environment == "production" and not production(self.c)
        ):
            raise ValueError()
        if self.php:
            for name in ("storage", "bootstrap/cache"):
                if not os.access(local(name), os.W_OK):
                    raise PermissionError()
            if local("bootstrap/cache/config.php").exists():
                raise PermissionError("clear stale config first")
        elif self.panel:
            if (
                not self.c.deployment.passenger_touch
                or not local("server.cjs").is_file()
            ):
                raise PermissionError()
        else:
            self.execute("systemctl", "cat", self.c.project.name + ".service")
        local("public")
        if not self.php and not self.panel:
            from dotenv import dotenv_values

            values = dotenv_values(local(".env"), interpolate=False)
            if values.get("HOST") != "127.0.0.1" or values.get("PORT") != "8000":
                raise ValueError("bind loopback")

    def prepare(self):
        if self.php:
            self.execute(
                "composer",
                "install",
                "--no-dev",
                "--prefer-dist",
                "--no-plugins",
                "--no-scripts",
                "--no-interaction",
                "--optimize-autoloader",
                timeout=600,
            )
            self.execute("php", "artisan", "package:discover", "--no-interaction")
            self.execute("php", "artisan", "--version")
        else:
            local("public").mkdir(exist_ok=True)
            self.execute(
                "npm",
                "ci",
                "--omit=dev",
                "--ignore-scripts",
                "--no-audit",
                "--no-fund",
                timeout=600,
            )
            self.execute("npm", "ls", "--omit=dev", "--depth=0")

    def manage(self, *args):
        if not self.php or args[0] != "migrate":
            raise ValueError()
        return self.execute(
            "php",
            "artisan",
            "migrate",
            "--force",
            "--no-interaction",
            *(["--pretend"] if "--plan" in args else []),
            timeout=300,
        )

    def restart(self):
        if self.php:
            self.execute("php", "artisan", "view:clear", "--no-interaction")
            self.execute("php", "artisan", "route:clear", "--no-interaction")
        elif self.panel:
            Passenger(self.c, self.execute).restart()
        else:
            VPS(self.c, self.execute).restart()

    def logs(self, n):
        if self.php:
            return ["tail", "-n", str(n), str(local("storage/logs/laravel.log"))]
        return (Passenger if self.panel else VPS)(self.c, self.execute).logs(n)


def host_for(c):
    if c.project.framework != "django" and c.deployment.provider != "docker":
        return Direct(c)
    return providers[c.deployment.provider](c)


class Docker(Host):
    files = ("ignore", "docker", "compose")

    def compose(self, *args):
        return self.execute(
            "docker", "compose", "-f", "compose.yaml", *args, timeout=600
        )

    def preflight(self):
        if not isinstance(self.c.project, Project):
            from .web import entry, production

            if not entry(self.c.project.framework == "laravel") or (
                self.c.deployment.environment == "production" and not production(self.c)
            ):
                raise ValueError("environment")
        if not local(".env").is_file() or "missing" in environment(self.c).values():
            raise ValueError("environment")
        if local("Dockerfile.dockerignore").exists():
            raise PermissionError()
        if (
            isinstance(self.c.project, Project)
            and self.c.database.engine == "postgresql"
        ):
            secret = local(".deploykit/pg_admin")
            if (
                not secret.is_file()
                or not secret.stat().st_size
                or (os.name == "posix" and secret.stat().st_mode & 0o077)
            ):
                raise PermissionError()
        self.execute("docker", "compose", "version")
        self.execute("docker", "info")

    def manage(self, *args):
        if self.c.project.framework == "laravel":
            if args[0] != "migrate":
                raise ValueError()
            return self.compose(
                "run",
                "--rm",
                "web",
                "php",
                "artisan",
                "migrate",
                "--force",
                "--pretend" if "--plan" in args else "--no-interaction",
            )
        if self.c.project.framework != "django":
            raise ValueError()
        return self.compose("run", "--rm", "web", "python", "manage.py", *args)

    def prepare(self):
        self.compose("config", "--quiet")
        if (
            isinstance(self.c.project, Project)
            and self.c.database.engine == "postgresql"
        ):
            self.compose("build", "db")
        self.compose("build", "web")
        if self.c.project.framework == "nodejs":
            return self.compose(
                "run", "--rm", "web", "npm", "ls", "--omit=dev", "--depth=0"
            )
        if self.c.project.framework == "laravel":
            return self.compose("run", "--rm", "web", "php", "artisan", "--version")
        self.manage("check", "--database", "default")
        self.security_check()
        self.manage(
            "shell",
            "-c",
            "from django.db import connection; connection.ensure_connection()",
        )

    def restart(self):
        self.compose("up", "-d", "--wait", "web")

    def logs(self, n):
        return [
            "docker",
            "compose",
            "-f",
            "compose.yaml",
            "logs",
            "--tail",
            str(n),
            "web",
        ]


providers: dict[str, type[Host]] = {"docker": Docker, "vps": VPS, "cpanel": Passenger}


@contextmanager
def lock():
    path = state() / "deploy.lock"
    with path.open("x") as f:
        f.write(str(os.getpid()))
    try:
        yield
    finally:
        path.unlink()


def deploy(
    c, approve, dry, skip_migrations, skip_static, archive, authorize_migrations
):
    host = host_for(c)
    if archive:
        if not isinstance(host, Passenger):
            raise ValueError()
        return bundle(c, False, dry)
    files = [names[k] for k in host.files]
    framework = c.project.framework
    inputs = {
        "nodejs": ["package.json", "package-lock.json"],
        "laravel": ["composer.json", "composer.lock", "artisan", "public/index.php"],
        "django": ["requirements.txt", "manage.py"],
    }[framework]
    if framework == "django":
        inputs.append(c.project.wsgi_module.replace(".", "/") + ".py")
    migrate = not skip_migrations and framework != "nodejs"
    collect = framework == "django" and c.static.collect and not skip_static
    plan = dict(
        provider=c.deployment.provider,
        files=files,
        install=inputs[0],
        framework=framework,
        migrate=migrate,
        collect=collect,
        restart=True,
        health=c.healthcheck.path,
    )
    if dry:
        return {"status": "plan", **plan}
    if c.deployment.environment == "production":
        if c.security.debug or not c.security.enforce_https:
            raise PermissionError()
        envfile = local(".env")
        if os.name == "posix" and envfile.exists() and envfile.stat().st_mode & 0o077:
            raise PermissionError()
    if migrate and not authorize_migrations:
        raise PermissionError()
    if not c.backup.enabled or not os.access(".", os.W_OK):
        raise PermissionError()
    if not all(local(k).is_file() for k in inputs):
        raise FileNotFoundError()
    for key in host.files:
        path = local(names[key])
        data = render(c, key)
        if path.exists() and path.read_text("utf8") != data:
            raise FileExistsError()
    host.preflight()
    if not approve(plan, "DEPLOY"):
        return plan
    with lock():
        uid = snapshot(c, files)
        changed = []
        step = "generate"
        health = None
        status = "failed"
        try:
            for k in host.files:
                if "created" in generate(c, k, False):
                    changed.append(names[k])
            step = "install and check database"
            host.prepare()
            if migrate:
                step = "migration approval"
                host.manage("migrate", "--plan")
                if not authorize_migrations:
                    raise PermissionError()
                step = "migrate"
                host.manage("migrate", "--noinput")
            if collect:
                step = "collectstatic"
                host.manage("collectstatic", "--noinput")
            step = "restart"
            host.restart()
            step = "health"
            for i in range(3):
                try:
                    health = http(c, c.healthcheck.path)
                    if health["status"] == 200 and health.get(
                        "revision_ok", c.healthcheck.expected_revision is None
                    ):
                        status = "success"
                        break
                except Exception:
                    pass
                time.sleep(1)
            if status != "success":
                status = "partial"
        except Exception as e:
            status = "partial" if changed or step != "generate" else "failed"
            step += ": " + type(e).__name__
        return record(
            c,
            "deploy",
            backup=uid,
            changed=changed,
            health=health,
            status=status,
            step=step,
        )
