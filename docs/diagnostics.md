# Diagnostic guide
Run `deploykit doctor --json` from a trusted checkout. Exit 1 means a failed check and 2 means an invocation or operation error. Warnings alone pass. SKIPPED does not establish health.

Use --live for subprocess probes which execute project startup code with the current environment. Use --online to contact the configured domain and run installed pip-audit (shares dependency names). Combining both also tests configured SMTP login. Only email test requests delivery. Choose --category environment, django, static, media, email, database, network, security or hosting. Evidence is deliberately limited. Run manage.py check locally for detailed tracebacks and remove credentials before sharing.
