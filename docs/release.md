# Release checklist

**Ready for staging.** Production sign-off requires the target-host checks below. No package, repository or site has been published.

## Reproduce the checks

Use a trusted checkout, fresh Python 3.12 environment and Docker Compose. Scripts use randomly named projects and remove test containers, networks and volumes. Images and build cache can remain locally.

```sh
python -m pip install -e ".[dev]"
ruff check src tests scripts
ruff format --check src tests scripts
mypy src
pytest --cov=deploykit --cov-fail-under=85
mkdocs build --strict
python -m build
python scripts/integration.py
python scripts/hosting_tests.py
python scripts/lifecycle.py
python scripts/service_tests.py --wheel dist/django_deploykit-0.1.0-py3-none-any.whl
```

Use --no-build only with the locally built test runner. Use a dedicated wheel directory containing public artifacts only. The runner mounts source, wheel directory and fixtures read-only. SMTP and SSH use loopback inside the runner. No ports are exposed on the host.

## Local evidence

| Scope | Result |
|---|---|
| Python 3.12 | 69 tests passed on Windows and 69 on Linux. Windows coverage reached 85.65%. Subprocess probe lines are outside the coverage recorder. |
| Package | Clean wheel installation and pip check passed. Ruff, mypy, strict documentation build and editable install checked locally. |
| PostgreSQL 17, MySQL 8.4, MariaDB 10.11 | Django migrations and connectivity, native backups, invalid CA refusal, endpoint mismatch refusal, checksum refusal, preservation of the changed row on refusal, and recovery of the original row after restore. |
| SMTP | Authenticated STARTTLS and implicit TLS against a local sink. Untrusted certificates, wrong passwords, --yes and dry runs produced no messages. One authorized message per mode reached the sink. |
| SSH | Paramiko refused an unknown host key and connected after the fixture installed the known key. A loopback server returned canned executable paths without running commands. |
| Redis 7 and Celery | A worker processed a task and returned the expected result through Redis. The service suite now includes Beat. Failover remains untested. |
| Apache 2.4.72 and Passenger 6.0.26 | Simulated account, archive manifest, deployment scripts, 403 traversal fix, HTTPS, static files, private paths, non-root worker, two restart methods and a revision-verified CLI deployment. |
| Nginx 1.26.3 and Gunicorn 27.0.1 | ACME challenge routing, HTTPS, spoofed forwarding headers, host rejection, static and media isolation, reload, 502 after backend shutdown and systemd-analyze verify. The lifecycle test separately boots systemd as PID 1 inside a networkless QEMU guest and uses Certbot against a local Pebble CA. No public certificates are requested. |
| Web | Compose built the Django image, became healthy, migrated SQLite, passed Django checks, restarted the web service and became healthy again. Public ingress remains untested. |
| Dependencies | pip-audit found no known advisories for 24 pinned Python runtime dependencies in the Windows verification environment. A separate audit of 35 packages including optional drivers found no known advisories. Image scans found open advisories. See SECURITY_REVIEW.md in the repository. |

The negative SMTP certificate check can produce an unknown-CA alert on the server. The implicit TLS listener encrypts the connection before SMTP negotiation, so the fixture does not require a second STARTTLS exchange. The authenticator checks for an encrypted transport.

## Before production

1. Recheck the full OS and Python matrix for the release commit. Audit the exact deployed container images. Arrange independent review of backup trust, credentials and permissions.
2. Verify cPanel scripts, web roots and restarts with a staging account. On an authorized VPS verify systemd identity, Nginx routing, firewall, proxy TLS handling and Certbot renewal.
3. Rehearse migrations, media access, mail policy and recovery on an isolated application copy. Verify the actual runtime account and keep an authenticated backup off-host.
4. Configure expected revision and monitor real ingress and database health. A file rollback does not restore application revision, database schema, dependencies or installed services.
5. Manual workflows also require a repository variable APPROVED_PYPI_SHA or APPROVED_PAGES_SHA matching the exact commit. Clear the corresponding variable after use. Verify name ownership, review workflow permissions and action versions, configure protected environments and Trusted Publishing before any separately authorized release.

## Database upgrades

Use Docker Compose 2.17+ with inline Dockerfile support. The PostgreSQL 17 build uses Alpine and a new pg_alpine volume. **Do not attach the previous Debian pg data directory or treat an empty volume as a migration.** Preserve the old release and volume. Stop writes, take verified logical backups including roles, check extension availability and locale compatibility, and restore into a separate staging database. Compare schemas, row counts, collation-sensitive queries, roles and application behavior before switching traffic. Rehearse rollback before cutover. Never remove the previous volume until recovery is verified.

The database fixture recipes are in scripts/services/Database.Dockerfile. Build each target (pg, mysql, maria) and scan the exact resulting local image with a current Trivy vulnerability database. For example, from the repository root follow this pattern for all three targets.

```sh
docker build -f scripts/services/Database.Dockerfile --target pg -t deploykit-pg:review scripts/services
docker image save -o pg.tar deploykit-pg:review
trivy image --input pg.tar --scanners vuln --severity HIGH,CRITICAL --exit-code 1
```

## Renewal and restart checks

Run the lifecycle suite on Linux amd64 Docker after the hosting tests build the base image. Use --renewal or --restart to select one test. The suite uses no public ports, privileged containers, host cgroup mounts or KVM. Allow 2 GiB guest memory plus Docker overhead. The internal ACME test uses a private CA and an isolated network. It checks that a new certificate serial is served over a trusted connection after forced renewal.

For a VPS with Nginx and a domain-specific Certbot lineage, run deploykit generate renewal. Review the generated shell script and install a root-owned executable copy in /etc/letsencrypt/renewal-hooks/deploy. Confirm the certificate directory matches the configured domain and verify the Certbot timer separately on staging. The hook validates Nginx before reloading and ignores unrelated certificate lineages.
