import pytest
from test_core import project as project

from deploykit.config import Config
from deploykit.generators import render


def test_nginx_stages(project):
    bootstrap = render(project, "nginx-bootstrap")
    assert "acme-challenge" in bootstrap and "proxy_pass" not in bootstrap
    vhost = render(project, "nginx")
    assert "listen 443 ssl" in vhost and "https://example.org$request_uri" in vhost
    assert "$host !=" in vhost and "disable_symlinks on" in vhost
    assert 'X-Forwarded-Ssl ""' in vhost
    assert "location /media/ { return 404;" in vhost
    project.security.enforce_https = False
    with pytest.raises(PermissionError):
        render(project, "nginx")
    project.deployment.environment = "development"
    assert "ssl_certificate" not in render(project, "nginx")


def test_apache_account(project):
    for account in (None, "root", "nobody"):
        project.deployment.cpanel_user = account
        with pytest.raises(PermissionError):
            render(project, "apache")
    project.deployment.cpanel_user = "storefront"
    vhost = render(project, "apache")
    assert 'DocumentRoot "/home/storefront/app/public"' in vhost
    assert 'PassengerPython "/home/storefront/app/.venv/bin/python"' in vhost
    assert "PassengerFriendlyErrorPages off" in vhost
    project.deployment.provider = "vps"
    with pytest.raises(PermissionError):
        render(project, "apache")


@pytest.mark.parametrize("account", ["../../tmp", "bad\nvalue", "/tmp", "-root"])
def test_account_format(project, account):
    data = project.model_dump()
    data["deployment"]["cpanel_user"] = account
    with pytest.raises(ValueError):
        Config.model_validate(data)


def test_health_shadow(project):
    project.healthcheck.path = "/static/ping"
    with pytest.raises(ValueError):
        Config.model_validate(project.model_dump())
