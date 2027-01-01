# CLI reference

Global flags work before or after commands. Use --json for scripting (logs emit one object per line), --no-color for plain output, --verbose for command metadata, --debug for sanitized error locations, --config FILE for project-relative YAML, --non-interactive for automation and --dry-run for previews. --yes accepts initialization defaults only. Read-only commands still run in preview mode. Use --help on each command.

| Command | Purpose |
|---|---|
| init --target cpanel --domain app.example.org | Detect and write new YAML |
| configure --target docker | Inspect or update provider and domain |
| doctor, check | Filter with --category and opt into --live or --online |
| fix | Select --static, --media, --permissions, --passenger, --database, --smtp or --security |
| generate KIND | Create a new file or verify identical content |
| package --target cpanel | Add --include-source only after reviewing code |
| deploy --target vps | Use --skip-static and --skip-migrations when appropriate. --bundle is cPanel only |
| static check, diagnose, fix, collect | Inspect storage, create root or run collectstatic |
| media check, diagnose, fix | Inspect uploads or create root |
| database check, test, status, backup, restore | test enables a Django connection |
| email check, diagnose, test | test needs --recipient and SEND |
| env check, list, validate, generate, diff | Inspect sources without values, generate example or show discrepancies |
| security audit, check, report | Security category. Use --online for installed pip-audit |
| ssl check, status, provision | Domain probes or VPS Certbot |
| backup create, list, verify, prune | Configuration history |
| restore, rollback | Select --id from history |
| migrate, restart | Run on current provider |
| status | Add --live --online for current checks or --ssh for remote executable discovery |
| logs --tail 100 --follow | Stream provider logs until interrupted |
| update --online | Compare PyPI release metadata without installing |
| version, help | Local CLI information |

Generator kinds are passenger, apache, gunicorn, nginx-bootstrap, nginx, systemd, docker, ignore, compose, env, gitignore, github-actions, healthcheck and htaccess. Wire healthcheck.health into Django URLs manually. Compare --dry-run output before merging changes. Existing files are never implicitly overwritten by generation.

### Approval words
After review use --confirm followed by the exact word. CONFIGURE, FIX, DEPLOY, COLLECT, MIGRATE, RESTART, PROVISION, SEND, BACKUP, PRUNE, RESTORE and RESTORE-DB are operation specific. Deployment also needs --approve-migrations or --skip-migrations. Automated approval bypasses the prompt. A successful check exits 0, failed diagnostics or partial deployment exit 1, and invalid input or execution errors exit 2. Status is an informational report.
