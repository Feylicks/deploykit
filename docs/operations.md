# Operations and recovery

## Static files
A file on disk can return 404 if the proxy uses another root, the URL prefix differs, a container lacks a volume or the web user cannot traverse parent directories. Run `deploykit static diagnose --live --online`. Compare STATICFILES_DIRS and STORAGES with the generated alias. Review collectstatic output in staging. WhiteNoise middleware should follow SecurityMiddleware. A missing representative asset skips the network test.

## Media
Keep uploads persistent and prevent script execution. Create a harmless deploykit-public.txt in the public media root to opt into the HTTP marker test. Never use WhiteNoise to serve uploads. Use authenticated views or signed object storage for private media. The private directory check is a heuristic.

## Database
Run `deploykit database test` from the application interpreter. If startup fails, inspect installed drivers, server support, access grants, DNS and the timeout. Run manage.py migrate --plan before approving migrations. The SQLite test refuses to create missing databases.

For native backup set DEPLOYKIT_DB_NAME to a root-level SQLite filename or simple database name. Use pg_dump and pg_restore with a protected pgpass file. For MySQL or MariaDB use the matching dump and client binaries with private client option files. Set DEPLOYKIT_DB_HOST and DEPLOYKIT_DB_PORT for native clients (defaults are 127.0.0.1 and 5432 or 3306). Endpoint metadata must match on restore. Non-loopback native clients require verified TLS. Use DEPLOYKIT_DB_CA for a trusted CA file. For PostgreSQL this sets PGSSLROOTCERT and verify-full, for MySQL it uses VERIFY_IDENTITY and for MariaDB it sets certificate verification. Supplying a CA enables the same checks on loopback. Verify the server identity and effective user separately. Configure equivalent TLS for Django in DATABASES. The CLI does not rewrite Django settings. This path is independent of Django connection settings. Stop writers and verify enough disk space.

```sh
deploykit database backup --confirm BACKUP
deploykit database restore --id BACKUP_ID --target storefront --dry-run
```

Only use trusted dumps. Verify the target server independently, then replace --dry-run with --confirm RESTORE-DB. A successful pre-restore backup is required before import and its ID is returned as recovery_backup. Failed native writes discard partial dump files. PostgreSQL uses clean and single-transaction options. MySQL imports may leave partial changes and unrelated tables. Test recovery on a disposable server before production.

## SMTP
Run `deploykit email diagnose --live --online`. Check DNS and firewall access, then provider requirements for implicit SSL (often 465) or STARTTLS (often 587). Select exactly one. Check application passwords and verified sender rules after authentication errors. Use `deploykit email test --recipient operator@example.org --dry-run` before SEND. SMTP acceptance does not establish inbox delivery.

## Security
Keep .env, logs and .deploykit outside public and version-controlled directories. Restrict Windows ACLs manually. Never publish raw backups. Redaction is heuristic. Online mode can disclose domain, asset paths and dependency names. SSL uses the verified certificate chain and rejects redirects at the health endpoint. Diagnostics inspect up to five same-host HTTPS redirects without forwarding to another origin. The first health request must return 200 directly. Resolve redirects at the proxy. Review HSTS before enabling. VPS provisioning uses certbot certonly in webroot mode under /var/www/letsencrypt. Serve the challenge directory on port 80 first. Install the reviewed HTTPS site after issuance and configure renewal and reload separately.

## Backup and rollback
```sh
deploykit backup create --confirm BACKUP
deploykit backup list
deploykit backup verify
deploykit rollback --id BACKUP_ID --dry-run
```

Review the file list then authorize RESTORE. Snapshots in .deploykit include selected configuration files, which may contain sensitive content. SHA-256 detects accidental corruption. Restoration overwrites current files and removes files marked absent. Rollback accepts repair and deployment IDs or a snapshot ID. It does not restore databases, installed dependencies, uploads, directory modes, empty directories, external services or application code. Restore the matching application revision independently. Prune applies only to file snapshots. Store database copies off-host under your own retention policy.
