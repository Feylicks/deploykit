# Configuration reference

init scans upward for manage.py, parses common literal settings without importing Django and creates deploykit.yml exclusively. Dynamic settings, settings packages and custom roots need operator review. If the engine cannot be inferred the proposed default is sqlite3. The doctor reads configuration relative to the detected working directory. Select another YAML file using --config staging.yml.

```yaml
version: 1
project:
  name: storefront
  python_version: "3.12"
  settings_module: storefront.settings
  wsgi_module: storefront.wsgi
deployment:
  provider: cpanel
  domain: shop.example.org
  environment: production
  passenger_touch: false
  apache_indexes: false
database:
  engine: mysql
static:
  collect: true
  root: staticfiles
  url: /static/
media:
  root: media
  url: /media/
security:
  enforce_https: true
  debug: false
healthcheck:
  path: /health/
  timeout: 10
backup:
  enabled: true
  retention: 7
required: [DJANGO_SECRET_KEY]
```

Django is the only framework and manage.py must live at the root. asgi_module is optional. Use cpanel, docker or vps and production or development. Database choices are sqlite3, sqlite, postgresql, mysql and mariadb. Roots are distinct single directory names. URL prefixes must be disjoint and end in a slash. Health timeout is 1–60 seconds. enforce_https selects the HTTP probe scheme. debug expresses intent only. Configure actual Django settings separately. Development does not suppress security checks.

List variable names under required. The system environment takes precedence over .env during inspection. Empty variables require review. DeployKit never sources shell scripts. Configure Django to read its environment before invoking live checks. Compose reads .env. No YAML passwords, duplicate keys, unknown fields or aliases are accepted. Backups must be enabled for deployment. Retention counts configuration snapshots.

## Production gates

A production deployment requires security.enforce_https enabled and security.debug disabled. Restrict .env to the owner on POSIX. After dependency installation, Django must pass `manage.py check --deploy --fail-level WARNING` before migrations. Review HSTS and the trusted reverse proxy boundary in staging. Only trust HTTPS forwarding headers from a proxy that replaces client-supplied values. A development profile does not enforce the production warning gate.

For release identity, set healthcheck.expected_revision to a non-secret build ID, such as a short commit hash. The generated health view reads DEPLOYKIT_REVISION from the running app environment and returns X-DeployKit-Revision. Set this value as part of the deployed artifact and compare it to the expected ID from your release job. Missing or stale revisions fail verification when configured. Without this setting a 200 response alone cannot identify a release.
