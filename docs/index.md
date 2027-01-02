![DeployKit](wordmark.svg)

# DeployKit

[Install the Node.js and Laravel preview](frameworks.md) with local npm or Composer launchers.

Deploy smarter. Debug faster. Ship confidently.

## Installation and quick start
In the source repository run `python -m pip install .` using Python 3.11+ in the application virtualenv. An isolated pipx installation sees only its own dependencies. Optional extras include ssh, postgres, mysql and dev. Avoid the unrelated deploykit distribution on PyPI.

Copy examples/demo into a private working directory. From that copy run

```sh
deploykit init --target docker
deploykit configure
deploykit doctor --json
deploykit deploy --dry-run
```

Missing directories are expected initially. Review the [diagnostic guide](diagnostics.md) and [configuration](configuration.md) before any changes. For a disposable Compose integration run `python scripts/integration.py` from an editable installation with Docker running.

## Choose a workflow

* [cPanel deployment](cpanel.md) covers dashboard transfers and SSH sessions.
* [VPS and Docker deployment](providers.md) covers existing hosts.
* [CLI reference](cli.md) lists options, approvals and exit behavior.
* [Operations](operations.md) covers errors and recovery.
* [Architecture](architecture.md) covers extension points and release preparation.

* [Release checklist](release.md) covers the Docker service suite and remaining external validation.
