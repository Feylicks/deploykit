from zipfile import ZipFile

import pytest
from test_core import project as project

from deploykit.config import local
from deploykit.generators import bundle, generate


def test_zip(project):
    local("requirements.txt").write_text("django")
    for k in [".env", "secret.key", "db.sqlite3", "file.sql", "normal.py"]:
        local(k).write_text("x")
    local("media").mkdir()
    local("media/x.py").touch()
    bundle(project, True, False)
    with ZipFile("deployment.zip") as z:
        assert "deployment/normal.py" in z.namelist()
        assert not any(
            z.read(k) == b"x" for k in z.namelist() if not k.endswith("normal.py")
        )
        for k in z.namelist():
            if k.endswith(".py"):
                compile(z.read(k), k, "exec")


def test_no_replace(project):
    generate(project, "passenger", False)
    assert "unchanged" in generate(project, "passenger", False)
    local("passenger_wsgi.py").write_text("custom")
    with pytest.raises(FileExistsError):
        generate(project, "passenger", False)
    with pytest.raises(PermissionError):
        generate(project, "htaccess", False)
