# Contributing
Create a feature branch. Install the dev extra in Python 3.11+ and run ruff format src tests, ruff check src tests, mypy src, pytest --cov=deploykit and mkdocs build --strict. Run python scripts/integration.py with an isolated Docker daemon. Add regression tests for failure and dry-run paths, document new flags, avoid external calls in unit tests and disclose compatibility changes. Submit a focused pull request under MIT.

Run `python scripts/service_tests.py` for the isolated service suite. To test a built distribution use `python scripts/service_tests.py --wheel dist/django_deploykit-0.1.0-py3-none-any.whl`. Review docs/release.md for the test scope. Keep private keys and integration output out of the repository.
