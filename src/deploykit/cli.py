import json
import os
import sys
from pathlib import Path

import typer
import yaml
from pydantic import ValidationError
from rich.console import Console

from . import __version__
from .config import detect, local
from .doctor import ProbeError

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Deploy smarter. Debug faster. Ship confidently.",
)


@app.callback()
def options(
    ctx: typer.Context,
    verbose: bool = False,
    debug: bool = False,
    json: bool = False,
    no_color: bool = False,
    dry_run: bool = False,
    config: str = "deploykit.yml",
    yes: bool = False,
    non_interactive: bool = False,
):
    if not config.endswith((".yml", ".yaml")):
        raise SafeError("Choose a project-relative YAML configuration")
    ctx.obj = dict(ctx.params)
    if (verbose or debug) and not json:
        typer.echo(
            f"DeployKit {__version__} | {ctx.invoked_subcommand} | Python {sys.version.split()[0]}",
            err=True,
        )
    ctx.obj["console"] = Console(
        no_color=no_color or not sys.stdout.isatty(),
        force_terminal=False if not sys.stdout.isatty() else None,
    )


def show(o, data):
    if o["json"]:
        typer.echo(json.dumps(data, default=str))
    else:
        o["console"].print(data, markup=False)


@app.command(help="Print installed version. Example: deploykit version")
def version(ctx: typer.Context):
    show(ctx.obj, {"DeployKit": __version__})


@app.command("help", help="Show commands. Example: deploykit help")
def guide(ctx: typer.Context):
    show(ctx.obj, ctx.find_root().get_help())


@app.command(help="Detect a project. Example: deploykit init --target docker")
def init(
    ctx: typer.Context, target: str = "", domain: str = "localhost", framework: str = ""
):
    o = ctx.obj
    if not target and (
        framework in ("nodejs", "laravel") or not Path("manage.py").is_file()
    ):
        target = "docker"
    if not target and not (o["non_interactive"] or o["json"] or o["yes"]):
        target = typer.prompt("Provider (cpanel/vps/docker)", default="cpanel")
    c, facts = detect(target or "cpanel", domain, framework)  # type: ignore[arg-type]
    p = local(o["config"])
    if not o["dry_run"]:
        with p.open("x", encoding="utf8") as f:
            yaml.safe_dump(c.model_dump(), f, sort_keys=False)
    show(o, dict(config=c.model_dump(), detected=facts, dry_run=o["dry_run"]))


def main():
    args = sys.argv[1:]
    flags: list[str] = []
    for flag in (
        "--json",
        "--verbose",
        "--debug",
        "--yes",
        "--dry-run",
        "--no-color",
        "--non-interactive",
    ):
        if flag in args:
            args.remove(flag)
            flags.append(flag)
    if "--config" in args and args.index("--config") + 1 < len(args):
        i = args.index("--config")
        flags.extend(args[i : i + 2])
        del args[i : i + 2]
    for p in [Path.cwd(), *Path.cwd().parents]:
        if any(
            (p / name).is_file()
            for name in ("manage.py", "deploykit.yml", "artisan", "package.json")
        ):
            os.chdir(p)
            break
    try:
        app(args=flags + args, standalone_mode=False)
    except Exception as e:
        msg = {
            FileNotFoundError: "Required file or executable missing. Check the project root and provider tools.",
            FileExistsError: "Existing file or active lock. Inspect it before retrying.",
            PermissionError: "Operation denied. Check ownership and provider capabilities.",
            ValueError: "Invalid input. Check configuration, project paths and command options.",
            KeyError: "Unknown template or missing field. Check the CLI reference.",
            StopIteration: "No matching history entry.",
        }.get(type(e), type(e).__name__)
        if isinstance(e, ValidationError):
            msg += " " + str([x["loc"] for x in e.errors()])
        elif isinstance(e, (SafeError, ProbeError)):
            msg = str(e)
        if "--debug" in flags:
            import traceback

            frame = traceback.extract_tb(e.__traceback__)[-1]
            msg += (
                f" ({type(e).__name__} in {Path(frame.filename).name}:{frame.lineno})"
            )
        typer.echo(
            json.dumps({"error": msg}) if "--json" in flags else "Error: " + msg,
            err="--json" not in flags,
        )
        raise SystemExit(2)


class SafeError(Exception):
    pass


def report(o, c, rows):
    from collections import Counter

    from rich.table import Table

    counts = Counter(x["status"] for x in rows)
    if o["json"]:
        show(
            o,
            dict(
                project=c.project.name,
                provider=c.deployment.provider,
                checks=rows,
                summary=counts,
            ),
        )
    else:
        from rich.text import Text

        t = Table(
            title=f"DeployKit {__version__}   {c.project.name} / {c.deployment.provider}",
            title_style="bold #6366F1",
            header_style="#22D3EE",
        )
        for title in ["Check", "Status", "Evidence / action", "ms"]:
            t.add_column(title)
        for x in rows:
            s = x["status"]
            t.add_row(
                x["id"],
                Text(
                    s,
                    style={
                        "PASS": "#22C55E",
                        "WARNING": "#F59E0B",
                        "FAILED": "#EF4444",
                    }.get(s, "dim"),
                ),
                Text(str(x["evidence"]) + " " + x["solution"]),
                str(x["duration_ms"]),
            )
        o["console"].print(t)
        show(o, dict(counts))
    if counts["FAILED"]:
        raise SystemExit(1)


@app.command(
    help="Inspect configuration and files. Example: deploykit doctor --category static --json"
)
@app.command("check", help="Run checks. Example: deploykit check --live")
def doctor(
    ctx: typer.Context, category: str = "", live: bool = False, online: bool = False
):
    from .config import load
    from .doctor import diagnose

    o = ctx.obj
    c = load(local(o["config"]))
    with (
        o["console"].status("Checking project", spinner="dots")
        if not o["json"] and o["console"].is_terminal
        else __import__("contextlib").nullcontext()
    ):
        rows = diagnose(c, category, live, online)
    report(o, c, rows)


def approval(o, confirm):
    def approve(plan, word):
        if o["dry_run"]:
            return False
        if confirm == word:
            return True
        if not o["non_interactive"] and not o["json"]:
            show(o, plan)
            if typer.prompt("Type " + word + " to proceed") == word:
                return True
        raise SafeError("Review --dry-run then authorize with --confirm " + word)

    return approve


def configuration(ctx):
    from .config import load

    c = load(local(ctx.obj["config"]))
    if c.project.framework != "django":
        name = ctx.command.name
        action = ctx.params.get("action")
        if (
            name in ("fix", "package", "static", "media", "email")
            or name == "database"
            or (name == "ssl" and action == "provision")
            or (name == "migrate" and c.project.framework != "laravel")
        ):
            raise SafeError("This operation is unavailable for " + c.project.framework)
        if name in ("restart", "logs", "migrate") and c.deployment.provider != "docker":
            raise SafeError("Use the Docker provider for this framework")
    return c


@app.command(help="Write a new template. Example: deploykit generate passenger")
def generate(ctx: typer.Context, kind: str):
    from .generators import generate

    show(ctx.obj, generate(configuration(ctx), kind, ctx.obj["dry_run"]))


@app.command(help="Build deployment.zip. Example: deploykit package --target cpanel")
def package(ctx: typer.Context, target: str = "cpanel", include_source: bool = False):
    from .generators import bundle

    if target != "cpanel":
        raise SafeError("Only cpanel supports packaging")
    show(ctx.obj, bundle(configuration(ctx), include_source, ctx.obj["dry_run"]))


@app.command(help="Preview safe changes. Example: deploykit fix --static --dry-run")
def fix(
    ctx: typer.Context,
    static: bool = False,
    media: bool = False,
    passenger: bool = False,
    database: bool = False,
    smtp: bool = False,
    permissions: bool = False,
    security: bool = False,
    confirm: str = "",
):
    from .recovery import repair

    keys = [
        "static",
        "media",
        "passenger",
        "database",
        "smtp",
        "permissions",
        "security",
    ]
    show(
        ctx.obj,
        repair(
            configuration(ctx),
            [k for k in keys if ctx.params[k]] or keys,
            approval(ctx.obj, confirm),
        ),
    )


@app.command(
    help="Deploy locally on the configured host. Example: deploykit deploy --target docker --dry-run"
)
def deploy(
    ctx: typer.Context,
    target: str = "",
    skip_migrations: bool = False,
    skip_static: bool = False,
    bundle: bool = False,
    approve_migrations: bool = False,
    confirm: str = "",
):
    from .config import Deployment
    from .providers import deploy

    o = ctx.obj
    c = configuration(ctx)
    if target:
        c.deployment = Deployment.model_validate(
            {**c.deployment.model_dump(), "provider": target}
        )
    if c.project.framework != "django" and (
        bundle or c.deployment.provider != "docker"
    ):
        raise SafeError("Node.js and Laravel deployment currently requires Docker")
    if c.project.framework == "nodejs":
        skip_migrations = True
    if not (skip_migrations or approve_migrations or bundle or o["dry_run"]):
        raise SafeError(
            "Review migrate --plan then choose --approve-migrations or --skip-migrations"
        )
    result = deploy(
        c,
        approval(o, confirm),
        o["dry_run"],
        skip_migrations,
        skip_static,
        bundle,
        approve_migrations,
    )
    show(o, result)
    if result.get("status") in ("failed", "partial"):
        raise SystemExit(1)


groups = {
    "static": "check collect diagnose fix",
    "media": "check diagnose fix",
    "database": "check test status backup restore",
    "email": "check diagnose test",
    "security": "audit check report",
    "ssl": "check status provision",
    "env": "check list validate generate diff",
    "backup": "create list verify prune",
    "migrate": "",
    "restart": "",
    "status": "",
    "rollback": "",
    "restore": "",
}


def register(command, actions):
    def handler(
        ctx: typer.Context,
        action: str = typer.Argument("", help=actions or "No subcommand"),
        confirm: str = "",
        id: str = "",
        target: str = "",
        recipient: str = "",
        live: bool = False,
        online: bool = False,
        ssh: bool = False,
    ):
        from .maintenance import execute

        if action not in (actions.split() or [""]):
            raise SafeError("Choose " + actions)
        o = ctx.obj
        c = configuration(ctx)
        if ssh:
            if command != "status":
                raise SafeError("--ssh is only available on status")
            from .ssh import capabilities

            show(o, capabilities(c.deployment.domain))
            return
        result = execute(
            c,
            command,
            action,
            approval(o, confirm),
            o["config"],
            id,
            target,
            recipient,
            live,
            online,
            o["dry_run"],
        )
        if isinstance(result, list) and result and "severity" in result[0]:
            report(o, c, result)
        else:
            show(o, result)
            if (
                command == "env"
                and action in ("validate", "check")
                and "missing" in result.values()
            ):
                raise SystemExit(1)

    app.command(
        command,
        help=f"{command.capitalize()} operations. {actions}. Example: deploykit {command} {actions.split(' ')[0]}"
        + (" --id BACKUP_ID --dry-run" if command in ("restore", "rollback") else ""),
    )(handler)


for cmd, actions in groups.items():
    register(cmd, actions)


@app.command(help="Read provider logs. Example: deploykit logs --tail 100")
def logs(ctx: typer.Context, tail: int = 100, follow: bool = False):
    from .maintenance import logs
    from .providers import providers

    c = configuration(ctx)
    for line in logs(providers[c.deployment.provider](c), tail, follow):
        show(ctx.obj, {"line": line})


@app.command(
    help="Validate and inspect configuration. Example: deploykit configure --domain example.org --dry-run"
)
def configure(
    ctx: typer.Context, domain: str = "", target: str = "", confirm: str = ""
):
    from .config import Config
    from .recovery import snapshot

    o = ctx.obj
    c = configuration(ctx)
    data = c.model_dump()
    if domain:
        data["deployment"]["domain"] = domain
    if target:
        data["deployment"]["provider"] = target
    new = Config.model_validate(data)
    if c != new and approval(o, confirm)(data, "CONFIGURE"):
        snapshot(c, [o["config"]])
        path = local(o["config"])
        tmp = local(o["config"] + ".tmp")
        with tmp.open("x", encoding="utf8") as f:
            yaml.safe_dump(data, f, sort_keys=False)
        tmp.replace(path)
    show(o, data)


@app.command(
    help="Query PyPI for released versions. Example: deploykit update --online"
)
def update(ctx: typer.Context, online: bool = False):
    import httpx

    data = {
        "installed": __version__,
        "upgrade": "Review verified releases before upgrading django-deploykit",
    }
    if online:
        response = httpx.get("https://pypi.org/pypi/django-deploykit/json", timeout=10)
        data["latest"] = (
            response.json()["info"]["version"]
            if response.status_code == 200
            else "unavailable"
        )
    show(ctx.obj, data)
