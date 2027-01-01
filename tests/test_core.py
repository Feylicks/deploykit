import pytest
import yaml

from deploykit.config import detect, load, local


@pytest.fixture()
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "manage.py").write_text(
        'os.environ.setdefault("DJANGO_SETTINGS_MODULE", "demo.settings")'
    )
    c, _ = detect("cpanel", "example.org")
    (tmp_path / "deploykit.yml").write_text(yaml.safe_dump(c.model_dump()))
    return c


def test_detect(project):
    assert load(local("deploykit.yml")) == project
    assert project.project.wsgi_module == "demo.wsgi"


@pytest.mark.parametrize("bad", ["../x", "/etc", "C:\\foo", "a/../x", "a:b"])
def test_paths(bad):
    with pytest.raises(ValueError):
        local(bad)


def test_yaml(project):
    for s in ("!!python/object:os.system {}", "version: 2", "password: test"):
        local("x").write_text(s)
        with pytest.raises((ValueError, yaml.YAMLError)):
            load(local("x"))
