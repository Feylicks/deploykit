import pytest
from test_core import project as project

from deploykit.config import local
from deploykit.recovery import records, repair, restore, verified


def test_repair(project):
    def ok(*args):
        return True

    repair(project, ["passenger", "media"], lambda *args: False)
    assert not local("media").exists()
    repair(project, ["passenger", "media"], ok)
    assert local("media").exists()
    row = records()[-1]
    restore(project, row, ok, "deploykit.yml")
    assert not local("passenger_wsgi.py").exists()
    row["files"]["x"] = None
    with pytest.raises(ValueError):
        verified(row)
