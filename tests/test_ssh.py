import sys
import types

from deploykit.ssh import capabilities


def test_trust(monkeypatch):
    class Fake:
        loaded = False
        rejected = False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def load_system_host_keys(self):
            self.loaded = True

        def set_missing_host_key_policy(self, p):
            self.rejected = p == "reject"

        def connect(self, domain, **kwargs):
            assert (
                self.loaded
                and self.rejected
                and kwargs["timeout"]
                and kwargs["username"] == "demo"
            )

        def exec_command(self, cmd, timeout):
            assert cmd.startswith("command -v ")
            return None, self, None

        def readline(self):
            return "/usr/bin/tool"

    monkeypatch.setenv("DEPLOYKIT_SSH_USER", "demo")
    monkeypatch.setitem(
        sys.modules,
        "paramiko",
        types.SimpleNamespace(SSHClient=Fake, RejectPolicy=lambda: "reject"),
    )
    assert capabilities("example.org")["python3"]
