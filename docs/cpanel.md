# cPanel
Run `deploykit package --target cpanel`. Source is omitted unless --include-source is given. The allowlist excludes many development files and custom assets. Inspect every archive for missing files and embedded secrets. The archive includes CPANEL_SETUP.md and a SHA-256 manifest. Compare against the trusted original.

With SSH, connect yourself and run DeployKit inside the selected virtual environment on the host. Check Python Selector and Application Manager for the exact executable and root. Only enable passenger_touch after the host confirms tmp/restart.txt support. Set apache_indexes only if Options is allowed. LiteSpeed and Apache aliases require host confirmation. No dashboard or API automation.

### Apache administrator configuration

On a self-managed Apache 2.4.49+ server with Passenger, headers and TLS modules, set deployment.cpanel_user to the confirmed unprivileged account name. Run `deploykit generate apache --dry-run` to review a virtual host for /home/ACCOUNT/app, a dedicated public/ document root, .venv/bin/python and certificates under /etc/letsencrypt/live/DOMAIN. Use the host's supported include mechanism and validate apache2ctl -t. Never paste this configuration into .htaccess or replace dashboard-managed settings.

For AH00035 and HTTP 403, check search permission on every parent directory as the web worker. A narrowly scoped group or ACL can allow traversal without listing the account home. Avoid recursive permission changes. Serve collected assets through the static alias only. Keep credentials, source, uploads and backup history outside public/. The test simulates this layout without a cPanel control plane.
