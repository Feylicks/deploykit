import pytest
import yaml
from test_core import project as project

from deploykit.config import local
from deploykit.generators import render
from deploykit.providers import Docker, deploy, lock


@pytest.mark.parametrize("engine", ["postgresql", "mysql", "sqlite3"])
def test_compose(project, engine):
    project.database.engine = engine
    services = yaml.safe_load(render(project, "compose"))["services"]
    assert ("db" in services) == (engine == "postgresql")
    assert services["web"]["ports"] == ["127.0.0.1:8000:8000"]


def test_lock(project):
    with lock(), pytest.raises(FileExistsError), lock():
        pytest.fail()


def test_failure(project, monkeypatch):
    project.deployment.provider = "docker"
    local("demo").mkdir()
    local("demo/wsgi.py").touch()
    local("requirements.txt").touch()
    monkeypatch.setattr(Docker, "preflight", lambda self: None)

    def fail(self):
        raise TimeoutError()

    monkeypatch.setattr(Docker, "prepare", fail)
    args = (project, lambda *a: True)
    assert deploy(*args, True, False, False, False, False)["status"] == "plan"
    assert not local(".deploykit").exists()
    with pytest.raises(PermissionError):
        deploy(*args, False, False, False, False, False)
    assert not local(".deploykit").exists()
    assert deploy(*args, False, True, False, False, False)["status"] == "partial"
