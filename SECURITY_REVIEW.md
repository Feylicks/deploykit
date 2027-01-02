# Security review of DeployKit 0.1.0

This maintainer review covers the repository, local test fixtures and public dependency metadata. It does not certify customer deployments or replace an independent assessment. Production approval remains open.

## Controls and decisions

| Area | Decision |
|---|---|
| CI supply chain | Resolve top-level action references to upstream commit IDs, disable persisted checkout credentials, and limit write permissions to manual publishing jobs. Review transitive actions and installations separately. |
| Release authority | main was unprotected, workflow defaults read-only, and no environments were configured at inspection. A publish job also requires the matching repository approval SHA. This safeguard cannot substitute for administrator-enforced rules. No publishing workflow was invoked. |
| Container builds | Generate the ignore file with the Dockerfile, reject per-Dockerfile ignore overrides, narrow file copies and test exclusion of fixture secrets. Verify all app directories before build. |
| Credentials | Keep the PostgreSQL administrator secret outside application environment files. Mount it only in the database container. Web and task containers drop capabilities and cannot gain privileges. Remove legacy admin credentials from local env files and rotate any previously exposed values. |
| Input and execution | Typed configuration rejects unsupported keys, unsafe paths and ambiguous YAML. Live probes, builds, package installers and migrations execute trusted project code. Use a private, single-writer checkout. Never run this against unreviewed pull requests with deployment secrets. |
| Recovery | The deployment lock coordinates local operations. Snapshot checksums detect corruption, not forgery. Keep independent authenticated recovery copies, restrict ACLs, and test restoration against the intended endpoint. MySQL imports can be partial. |
| Network and identity | TLS verification, bounded redirects, SSH known hosts, server-side host and forwarding rules, explicit SMTP delivery and revision checks are covered by regression tests. Restrict egress, review DNS, and do not trust application logs to be free of secrets. |
| Python packages | pip-audit and pip check passed for 35 pinned Windows runtime packages including Paramiko, psycopg, psycopg-binary and mysqlclient. This is a point-in-time advisory lookup, not source verification. |

## Container findings

Trivy 0.69.3 inspected saved local images offline after downloading the public vulnerability database. Counts are package findings, including repeated advisory IDs across different packages. They are not proof that an application is exploitable. Local image IDs below are not registry manifest digests.

| Reference | High | Critical | High or critical with a listed fix | Image ID |
|---|---:|---:|---:|---|
| mariadb:10.11 | 29 | 1 | 30 | sha256:8d3cac5e0b39f6fb7d4de62596ae3b5e7ea22c7f2c5cdd37dd26098c51a083d9 |
| mysql:8.4 | 42 | 2 | 44 | sha256:0f40c58db35a399d5d076e17bbd2adf116136b24a9842dec69fd2b04d9d2e748 |
| postgres:17 | 129 | 2 | 44 | sha256:27aa017e1766f3ab3af3701c15f045b222603c679d06876caadc9d24f6093ade |
| python:3.12-slim | 54 | 0 | 0 | sha256:723f5e668f1236dad0dddf33cafd94cf6761ae91d42885cc04213133fb41d6d9 |
| redis:7-alpine | 13 | 0 | 13 | sha256:bb8953020f6597e47d5d699a9910a25d77a69608dbd58e0f722940598ed85fc0 |

All three database images reported CVE-2025-68121 in the Go standard library bundled with gosu. The MySQL image also reported CVE-2026-144304 in certifi and PostgreSQL reported CVE-2026-6653 in libxml2. Keep these images isolated from customer data. Select patched vendor rebuilds, rescan exact deployment artifacts, rerun service and restoration tests, and obtain explicit review of residual findings before rollout. A fixed library version does not guarantee an updated vendor image. No exceptions were silently accepted.

## Outstanding validation

Verify real host policies, TLS renewal, credential rotation, queue failure handling and application-specific restores on authorized staging accounts. Review cloud storage ACLs and exact runtime images. The repository owner should set branch protections, configure independent release approvals and choose a private contact channel. Do not attach raw logs, dumps or environment files to issue reports.

References: [GitHub secure use](https://docs.github.com/en/actions/reference/security/secure-use), [private reporting availability](https://docs.github.com/en/code-security/concepts/vulnerability-reporting-and-management/repository-security-advisories).

## Direct hosted applications

The hosting simulations ran installs, Artisan and Node under the application account, with networking disabled during runtime checks. Both providers validated the TLS certificate against a disposable local trust anchor and rejected unexpected hosts, hidden files and secondary PHP entry points in Laravel. Application checks reject root, account and directory mismatches, writable shared application roots, linked or overly permissive environment files and stale cached Laravel configuration. Systemd reads the unit from an administrator-controlled location. Node reads the app environment after privilege separation.

The administrator must audit generated files before copying them into privileged locations. Never link live service configuration to writable application files. Keep public assets separate from uploads. npm start, Node entry points, Artisan discovery and migrations execute trusted project code. Do not run deployment commands against unreviewed source. The PHP-FPM and Passenger examples assume a dedicated Linux account and compatible server modules. Hosting tests do not establish real account permissions or replace image vulnerability scans.
