import pytest
from test_core import project as project

from deploykit.doctor import diagnose


def test_static(project):
    rows = diagnose(project, "static")
    assert rows[0]["automatic"] and rows[0]["status"] == "FAILED"
    assert rows[-1]["status"] == "SKIPPED"


def test_db(project, monkeypatch):
    monkeypatch.setattr(
        "deploykit.doctor.runtime",
        lambda c, k: {"db": {"vendor": "sqlite"}, "pending": []}[k],
    )
    assert all(r["status"] == "PASS" for r in diagnose(project, "database", True))


def test_timeout(project, monkeypatch):
    def timeout(*a):
        raise TimeoutError("sensitive")

    monkeypatch.setattr("deploykit.doctor.http", timeout)
    monkeypatch.setattr("deploykit.doctor.certificate", timeout)
    monkeypatch.setattr("socket.getaddrinfo", timeout)
    rows = diagnose(project, "network", online=True)
    assert all(
        r["status"] == "FAILED" and r["evidence"] == "TimeoutError" for r in rows
    )


def test_invalid(project):
    with pytest.raises(ValueError):
        diagnose(project, "oops")
