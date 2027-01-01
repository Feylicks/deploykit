"""Loopback-only SSH trust test. The server returns canned output and executes nothing."""

import os
import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import paramiko

from deploykit.ssh import capabilities


def check_trust():
    home = Path.home() / ".ssh"
    home.mkdir(mode=0o700)
    identity = paramiko.RSAKey.generate(2048)
    identity.write_private_key_file(str(home / "id_rsa"))
    key = paramiko.RSAKey.generate(2048)

    class Fixture(paramiko.ServerInterface):
        def get_allowed_auths(self, username):
            return "publickey"

        def check_auth_publickey(self, username, pub):
            return (
                paramiko.AUTH_SUCCESSFUL
                if username == "fixture" and pub == identity
                else paramiko.AUTH_FAILED
            )

        def check_channel_request(self, kind, chanid):
            return (
                paramiko.OPEN_SUCCEEDED
                if kind == "session"
                else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
            )

        def check_channel_exec_request(self, channel, command):
            if command == b"command -v python3":
                channel.send(b"/usr/bin/python3\n")
            channel.send_exit_status(0)
            channel.shutdown_write()
            return True

    with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(12)
        port = listener.getsockname()[1]
        os.environ.update(DEPLOYKIT_SSH_PORT=str(port), DEPLOYKIT_SSH_USER="fixture")

        def serve():
            sock, _ = listener.accept()
            with paramiko.Transport(sock) as server:
                server.add_server_key(key)
                server.start_server(server=Fixture())
                channels = []
                while server.is_active():
                    chan = server.accept(0.25)
                    if chan:
                        channels.append(chan)

        for known in (False, True):
            future = pool.submit(serve)
            if known:
                hosts = paramiko.HostKeys()
                hosts.add(f"[127.0.0.1]:{port}", key.get_name(), key)
                hosts.save(str(home / "known_hosts"))
                values = capabilities("127.0.0.1")
                assert values["python3"] and sum(values.values()) == 1
            else:
                try:
                    capabilities("127.0.0.1")
                except paramiko.SSHException:
                    pass
                else:
                    raise AssertionError("unknown host accepted")
            try:
                future.result(timeout=10)
            except (EOFError, ConnectionResetError):
                if known:
                    raise
    print("SSH unknown-key refusal and trusted-key discovery passed", flush=True)
