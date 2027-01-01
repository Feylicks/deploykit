"""Read-only SSH capability discovery. No shell fragments from configuration."""

import os
import re


def capabilities(domain: str) -> dict[str, bool]:
    import paramiko

    user = os.environ["DEPLOYKIT_SSH_USER"]
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", user):
        raise ValueError()
    port = int(os.getenv("DEPLOYKIT_SSH_PORT", "22"))
    if not 1 <= port <= 65535:
        raise ValueError("invalid port")
    with paramiko.SSHClient() as client:
        client.load_system_host_keys()
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        client.connect(
            domain,
            username=user,
            port=port,
            timeout=10,
            auth_timeout=10,
            banner_timeout=10,
            allow_agent=True,
            look_for_keys=True,
        )
        result = {}
        for tool in (
            "python3",
            "cloudlinux-selector",
            "passenger-config",
            "nginx",
            "systemctl",
            "docker",
        ):
            _, stdout, _ = client.exec_command("command -v " + tool, timeout=8)
            result[tool] = bool(stdout.readline().strip())
        return result
