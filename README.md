![DeployKit](docs/wordmark.svg)

# DeployKit

[Node.js and Laravel preview](docs/frameworks.md) includes local npm and Composer launchers, direct cPanel and VPS hosting, and Docker Compose deployment.

**Deploy smarter. Debug faster. Ship confidently.**

[![CI](https://github.com/Feylicks/deploykit/actions/workflows/ci.yml/badge.svg)](https://github.com/Feylicks/deploykit/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-6366F1)
![MIT](https://img.shields.io/badge/license-MIT-22D3EE)
[![Local coverage](https://img.shields.io/badge/coverage_local-85.65%25-6366F1)](ROADMAP.md)

A local Django CLI for diagnosing a checkout, building a no-SSH Passenger archive and applying reviewed deployment plans. Version 0.1.0 is unreleased. Read the [verification notes](ROADMAP.md) before using real infrastructure.

## Installation

Use a trusted checkout and Python 3.11 or later. Activate the application's virtual environment for Django diagnostics.

```sh
python -m pip install .
deploykit version
```

For an isolated CLI use `pipx install .`. Its interpreter needs Django and the project's dependencies for live probes. The existing PyPI package called deploykit belongs to another project. This checkout builds django-deploykit. Only after a verified release use `pip install django-deploykit` or `pipx install django-deploykit`.

## Quick start

From the directory containing manage.py, try the following commands. For a disposable project, copy examples/demo first.

```sh
deploykit init --target cpanel --domain app.example.org
deploykit configure
deploykit doctor --category static
deploykit fix --static --dry-run
deploykit package --target cpanel
```

Example abbreviated diagnostic for a new checkout

```text
Check              Status    Evidence / action
static.directory   FAILED    False  Directory missing. Run deploykit fix --static
static.assets      WARNING   False  No CSS or JS found. Review collectstatic and STORAGES
static.http        SKIPPED   Enable --live or --online, or install the optional tool
```

Read deployment/CPANEL_SETUP.md in deployment.zip. The default archive omits source and credentials. Upload your reviewed application separately.

## Supported workflows

| Target | What DeployKit does | What the operator supplies |
|---|---|---|
| cPanel | Passenger entry, scripts, archive, optional restart marker | Python app registration and confirmed host capabilities |
| Ubuntu or Debian VPS | Gunicorn, Nginx and systemd templates, local restart and Certbot command | Installed service, grants, DNS and TLS policy |
| Docker Compose | Web, volumes, optional PostgreSQL and task services | Reviewed build context, external proxy and secrets |

Diagnostics, JSON reports, file snapshots and generators run locally. Live probes execute trusted Django code. Online probes contact configured services. File rollback cannot undo migrations. Review [security boundaries](SECURITY.md).

## Verification

The [release checklist](docs/release.md) explains the isolated service tests, TLS checks and remaining production gates. Test without publishing using `python scripts/service_tests.py`. Run `python scripts/hosting_tests.py` to exercise Apache with Passenger and Nginx with Gunicorn. The service suite needs Docker Compose and uses private test data only.

## Architecture

Typer delegates to typed configuration, diagnostic functions and host adapters. A deployment verifies local prerequisites, records a snapshot, prepares the app and checks HTTP health. Provider commands run on the current machine. SSH discovery only inspects available tools.

## Project

Read the [local documentation](docs/index.md), [roadmap](ROADMAP.md) and [contributing guide](CONTRIBUTING.md). Report security issues privately following SECURITY.md. To preview the planned Pages site, install the dev extra and run `mkdocs serve`.

Created by Felix Onyekwere Nweke. [MIT license](LICENSE).
