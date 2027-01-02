"""Exercise both locally installed launcher packages without registry access."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2]


def smoke(framework):
    with TemporaryDirectory(prefix="deploykit smoke ") as tmp:
        cwd = Path(tmp)
        env = dict(
            os.environ, DEPLOYKIT_PYTHON=sys.executable, COMPOSER_DISABLE_NETWORK="1"
        )

        def run(*args):
            return subprocess.check_output(args, cwd=cwd, env=env, text=True)

        if framework == "nodejs":
            shutil.copytree(root / "examples/node", cwd, dirs_exist_ok=True)
            run(
                "npm",
                "install",
                "--offline",
                "--install-links",
                "--ignore-scripts",
                "--no-audit",
                "--no-fund",
                "--save-dev",
                str(root / "launchers/npm"),
            )
            launcher = cwd / "node_modules/.bin/deploykit"
        else:
            (cwd / "composer.json").write_text(
                json.dumps(
                    {
                        "repositories": [
                            {
                                "type": "path",
                                "options": {"symlink": False},
                                "url": str(root / "launchers/composer"),
                            },
                            {"packagist.org": False},
                        ],
                        "require-dev": {"feylicks/deploykit": "@dev"},
                    }
                )
            )
            run(
                "composer",
                "install",
                "--no-plugins",
                "--no-scripts",
                "--no-interaction",
            )
            launcher = cwd / "vendor/bin/deploykit"
            (cwd / "composer.json").write_text(
                '{"require":{"laravel/framework":"^12.0"}}'
            )
            (cwd / "artisan").touch()
        result = json.loads(run(launcher, "init", "--json"))
        assert result["config"]["project"]["framework"] == framework
        assert (
            json.loads(run(launcher, "deploy", "--dry-run", "--json"))["provider"]
            == "docker"
        )
        env["DEPLOYKIT_PYTHON"] = "relative"
        assert subprocess.run([launcher, "version"], env=env, cwd=cwd).returncode == 2
        print(framework, "launcher passed")


for name in ("nodejs", "laravel"):
    smoke(name)
