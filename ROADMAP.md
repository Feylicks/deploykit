# Implementation plan
Checked stages indicate a locally implemented baseline. Outstanding release gates and unsupported features are listed below.

- [x] 1. Typed configuration, inspection without Django imports, CLI, packaging and CI
- [x] 2. Structured checks with opt-in runtime and network probes
- [x] 3. Passenger bundles and reversible file repairs
- [x] 4. VPS and Compose plans, execution and integration fixtures
- [x] 5. Recovery, maintenance and monitoring
- [x] 6. Release validation, guides and publishing gates

Production deployment and publication require separate authorization.

## Verification log

1. Windows Python 3.12 foundation, detection, YAML and path tests passed after fixing drive-root paths. CI matrix pending.
2. Eleven combined tests, Ruff and mypy passed. Live provider coverage, redirect chains and deeper storage checks remain open.
3. Fourteen tests and static checks passed. cPanel bundle and file repair tested locally. Host dashboard behavior unverified.
4. Nineteen tests, Ruff and mypy passed. Local Compose image, health, migrations and Django checks passed. External VPS and cPanel are unverified.
5. Twenty-four tests plus Ruff and mypy passed, including SQLite round trip, target refusal and credential masking. Server databases, Certbot and live SMTP remain unverified.
6. Hatchling built the sdist and a wheel from it. Editable installation and a separate clean Windows runtime passed pip check. The installed CLI detected the demo, generated templates, exported the archive with source and previewed deployment. Strict MkDocs build passed. Existing deploykit PyPI name occupied. django-deploykit returned 404 at inspection. This is not a reservation.

## Hardening pass

- [x] Exercise the installed wheel against PostgreSQL, MySQL and MariaDB with TLS, refusal cases and native recovery.
- [x] Test SMTP TLS modes, SSH trust, Redis and a Celery worker on isolated Docker networking.
- [x] Add production warning checks, private POSIX history, atomic snapshot and native dump writes, operation locks, duplicate YAML rejection and improved archive and log screening.
- [x] Check ordinary requirement specifiers, trace same-host HTTPS redirects, support optional revision verification, additional Docker packages and SMTP failure classification.
- [x] Add automated service and audit gates. See [the verification report](docs/release.md).

- [x] Simulate Apache/Passenger and Nginx/Gunicorn inside isolated Docker containers. Exercise HTTPS, restart, file exposure controls, forwarding, ACME routing and systemd unit validation.

## Remaining production gates

- [ ] Run the full Python and OS matrix including macOS. Audit optional drivers and exact production images. Arrange an independent security review.
- [ ] Validate Apache and LiteSpeed cPanel accounts, Nginx, systemd and Certbot on a real VPS, production mail policy, Celery Beat and application-specific recovery on authorized staging systems.
- [ ] Review application storage, credentials and Docker context. Dynamic settings, cloud stores and nested or URL dependency manifests require manual review. DNS can exceed HTTP timeouts.
- [ ] Configure protected release environments, private reporting and package ownership before separately authorized publication.

## Future scope

SSH discovers capabilities only. Custom template overlays, automatic infrastructure provisioning and rollback of services, data, directory modes and application revisions remain outside this release. Database and SMTP repairs provide manual guidance.
