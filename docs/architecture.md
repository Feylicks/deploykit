# Architecture

```mermaid
flowchart LR
  CLI --> Config
  Config --> Diagnostics
  Config --> Plan
  Plan --> Snapshot
  Snapshot --> Host
  Host --> Health
  Health --> History
```

## Provider development
Subclass Host in providers.py. Define template keys, preflight, restart and logs. Override prepare and manage for containerized runtimes. Register the provider and extend the Provider literal. Inject a fake execute callable for tests. Keep arguments separate, validate settings, refuse unsupported actions and cover permission failures and health timeouts.

## Contributing
Install with `pip install -e ".[dev]"`. Run pytest --cov=deploykit, ruff check src tests, ruff format --check src tests, mypy src, mkdocs build --strict and python -m build. Include a sanitized regression fixture. Keep database and provider integration isolated.

## FAQ
**Can DeployKit operate without SSH?** Use a cPanel archive. The local CLI cannot register an app in a dashboard.

**Can I use an existing host?** Yes, after checking permissions, service names and the templates. For SSH discovery install the ssh extra, populate known_hosts independently, set DEPLOYKIT_SSH_USER and optionally DEPLOYKIT_SSH_PORT (default 22) and use status --ssh. The remote login uses keys or an agent. No remote changes are made.

**Why are some results skipped?** Live checks execute project code and online checks contact services. Enable those flags only for trusted projects.

## Changelog
0.1.0 is the initial unreleased CLI. Before a release, protect the pypi and github-pages environments, configure Trusted Publishing for release.yml, enable Pages via Actions, verify distribution ownership and review the repository roadmap. Documentation and releases use separate manually dispatched workflows.
