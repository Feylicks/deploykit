# Implementation plan

## Verification update

All 16 jobs passed for 0ce878c across [CI](https://github.com/Feylicks/deploykit/actions/runs/53306486304) and [Integration](https://github.com/Feylicks/deploykit/actions/runs/53306486350) after two queued macOS jobs were retried. Integration verified new process IDs and healthy responses for Gunicorn and Node.js, Certbot renewal and all four hosting simulations.

### Python and Redis gates

- [x] Replace the generated Python slim runtime with a digest-pinned Alpine build. Keep pip in the dependency build stage. Verify that the standalone Python 3.12 runtime and the generated Django demo each have zero high and critical findings in the comparison scan.
- [x] Patch the Redis 7 runtime and check non-root operation, a read-only root filesystem, persistent data after restart and Celery worker and Beat operation. The Redis comparison scan returned zero high and critical findings.
- [ ] Rebuild and rescan the exact customer application and task images with current vulnerability data and review native dependencies. See [release guidance](docs/release.md) and [scan scope](SECURITY_REVIEW.md).

All 16 jobs passed for bcf8dd5 across [CI](https://github.com/Feylicks/deploykit/actions/runs/53265780721) and [Integration](https://github.com/Feylicks/deploykit/actions/runs/53265780709). This included all four direct hosting simulations.

### Database and lifecycle gates

- [x] Rebuild PostgreSQL 17, MySQL 8.4 and MariaDB 10.11. The saved replacement images returned zero high or critical findings in the local comparison scan. See [security review](SECURITY_REVIEW.md) for the exact IDs and limits.
- [x] Verify all three database restore paths and the generated PostgreSQL Compose stack. Existing installations need a logical migration to the new Alpine volume.
- [x] Issue and renew a disposable certificate through Certbot and Pebble HTTP-01. Verify the generated Nginx deploy hook and a changed, trusted certificate serial on the live TLS listener.
- [x] Exercise a real systemd PID 1 inside a network-isolated Docker/QEMU guest. Verify Gunicorn restart with a new PID and healthy HTTP response. The lifecycle suite also requires Node.js to pass the same checks.


All 16 jobs passed for private commit 7e5c9f0 across [CI](https://github.com/Feylicks/deploykit/actions/runs/53257999425) and [Integration](https://github.com/Feylicks/deploykit/actions/runs/53257999594), including persistent Celery Beat scheduling.

All 16 jobs passed for 78f4a25 across [CI](https://github.com/Feylicks/deploykit/actions/runs/53259364153) and [Integration](https://github.com/Feylicks/deploykit/actions/runs/53259364220).

Direct hosting previews passed four local isolated HTTPS simulations with Node 24 and Laravel 12. Apache Passenger handled Node, Nginx proxied Node, and both servers used PHP-FPM for Laravel. The systemd unit was verified with systemd-analyze and its command executed separately. Actual hosting account restrictions and service-manager policy remain staging gates.

Node.js and Laravel also support Docker Compose. Local Docker tests verified Node 24 health and Laravel 12 on PHP 8.3 Apache with three SQLite migrations and HTTP 200 on /up. Local npm and Composer launcher installation was exercised offline. Remaining work includes staging behind real TLS, image advisory remediation, application-specific dependency review and recovery drills. No release has been authorized.

Checked stages indicate a locally implemented baseline. Outstanding release gates and unsupported features are listed below.

- [x] 1. Typed configuration, inspection without Django imports, CLI, packaging and CI
- [x] 2. Structured checks with opt-in runtime and network probes
- [x] 3. Passenger bundles and reversible file repairs
- [x] 4. VPS and Compose plans, execution and integration fixtures
- [x] 5. Recovery, maintenance and monitoring
- [x] 6. Release validation, guides and publishing gates

Production deployment and publication require separate authorization.

## Verification log

1. Windows Python 3.12 foundation, detection, YAML and path tests passed after fixing drive-root paths. See the completed GitHub matrix below.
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

- [x] [CI run 1](https://github.com/Feylicks/deploykit/actions/runs/53200949752) passed all 12 combinations of Python 3.11–3.14 and Windows, Ubuntu and macOS on 0767b31. [Integration run 1](https://github.com/Feylicks/deploykit/actions/runs/53200949772) passed container, hosting, services and security. All 16 jobs were rechecked against the original commit.
- [x] Audit the runtime and optional SSH, PostgreSQL and MySQL Python packages and inspect five local container images. See SECURITY_REVIEW.md for findings.
- [ ] Arrange an independent security review and review CI-only images separately.
- [ ] Validate Apache and LiteSpeed cPanel accounts, Nginx, systemd and Certbot on a real VPS, production mail policy, Celery Beat and application-specific recovery on authorized staging systems.
- [ ] Review application storage, credentials and Docker context. Dynamic settings, cloud stores and nested or URL dependency manifests require manual review. DNS can exceed HTTP timeouts.
- [ ] Configure branch protection and protected release environments, confirm a confidential reporting channel and package ownership. Publication requires separate authorization.

## Future scope

SSH discovers capabilities only. Custom template overlays, automatic infrastructure provisioning and rollback of services, data, directory modes and application revisions remain outside this release. Database and SMTP repairs provide manual guidance.
