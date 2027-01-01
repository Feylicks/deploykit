"""Isolated Django probes. Invoked only for a trusted application."""

import importlib
import json
import os
import sys
from pathlib import Path


def probe():
    import django
    from django.conf import settings as s
    from django.core.mail import EmailMessage, get_connection
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    django.setup()
    action = sys.argv[1]
    if action == "db":
        db = connection.settings_dict
        if connection.vendor == "sqlite" and not Path(db["NAME"]).is_file():
            raise FileNotFoundError()
        connection.ensure_connection()
        connection.check_database_version_supported()
        return {
            "vendor": connection.vendor,
            "version": connection.get_database_version(),
        }
    if action == "pending":
        if (
            connection.vendor == "sqlite"
            and not Path(connection.settings_dict["NAME"]).is_file()
        ):
            raise FileNotFoundError()
        executor = MigrationExecutor(connection)
        return [
            f"{m.app_label}.{m.name}"
            for m, _ in executor.migration_plan(executor.loader.graph.leaf_nodes())
        ]
    if action == "startup":
        return all(
            callable(importlib.import_module(m).application) for m in sys.argv[2:]
        )
    if action == "smtp":
        if s.EMAIL_BACKEND != "django.core.mail.backends.smtp.EmailBackend":
            raise ValueError()
        if not (s.EMAIL_USE_TLS ^ s.EMAIL_USE_SSL):
            raise ValueError()
        with get_connection(timeout=8) as backend:
            if len(sys.argv) > 2:
                return (
                    EmailMessage(
                        "DeployKit test",
                        "SMTP test",
                        to=[sys.argv[2]],
                        connection=backend,
                    ).send()
                    == 1
                )
            return True
    if action == "info":
        return dict(
            debug=s.DEBUG,
            key=len(s.SECRET_KEY) >= 50
            and len(set(s.SECRET_KEY)) >= 5
            and not s.SECRET_KEY.startswith("django-insecure-"),
            hosts=sys.argv[2] in s.ALLOWED_HOSTS and "*" not in s.ALLOWED_HOSTS,
            csrf=all(x.startswith("https://") for x in s.CSRF_TRUSTED_ORIGINS),
            cookies=s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE,
            https=s.SECURE_SSL_REDIRECT,
            static=s.STATIC_URL == sys.argv[3]
            and str(s.STATIC_ROOT) == str(Path.cwd() / sys.argv[4]),
            media=s.MEDIA_URL == sys.argv[5]
            and str(s.MEDIA_ROOT) == str(Path.cwd() / sys.argv[6]),
            dirs=all(
                Path(x[1] if isinstance(x, tuple) else x).is_dir()
                for x in s.STATICFILES_DIRS
            ),
            storage="staticfiles" in s.STORAGES,
            white=not any("whitenoise" in x for x in s.MIDDLEWARE)
            or "whitenoise.middleware.WhiteNoiseMiddleware" in s.MIDDLEWARE,
            tls=s.EMAIL_USE_TLS ^ s.EMAIL_USE_SSL,
            sender="@" in s.DEFAULT_FROM_EMAIL
            and not s.DEFAULT_FROM_EMAIL.endswith("@localhost"),
            smtp=s.EMAIL_HOST,
            port=s.EMAIL_PORT,
        )
    raise ValueError()


if __name__ == "__main__":
    sys.path.insert(0, os.getcwd())
    import smtplib
    import socket
    import ssl

    try:
        print(json.dumps(probe()))
    except smtplib.SMTPAuthenticationError:
        sys.exit(21)
    except ssl.SSLCertVerificationError:
        sys.exit(22)
    except smtplib.SMTPNotSupportedError:
        sys.exit(23)
    except smtplib.SMTPRecipientsRefused:
        sys.exit(24)
    except (TimeoutError, socket.gaierror, ConnectionError):
        sys.exit(25)
