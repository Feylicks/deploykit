import sqlite3

import pytest
from test_core import project as project

from deploykit.database import transfer
from deploykit.maintenance import redact


def test_sqlite(project, monkeypatch):
    monkeypatch.setenv("DEPLOYKIT_DB_NAME", "test.db")
    db = sqlite3.connect("test.db")
    db.execute("create table example(i)")
    db.commit()
    db.close()

    def ok(*a):
        return True

    row = transfer(project, "", "", ok)
    with pytest.raises(ValueError):
        transfer(project, row["id"], "wrong.db", ok)
    db = sqlite3.connect("test.db")
    db.execute("drop table example")
    db.close()
    transfer(project, row["id"], "test.db", ok)
    db = sqlite3.connect("test.db")
    assert db.execute("select * from example").fetchall() == []
    db.close()


@pytest.mark.parametrize(
    "line",
    ["Authorization: Bearer xxx", "API_KEY=xxx", "mysql://a:xxx@host", "password: xxx"],
)
def test_mask(line):
    assert "xxx" not in redact(line)
