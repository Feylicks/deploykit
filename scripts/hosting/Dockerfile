FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends apache2 libapache2-mod-passenger nginx openssl systemd && rm -rf /var/lib/apt/lists/*
RUN python -m pip install --disable-pip-version-check "Django>=5.2,<6.1" gunicorn typer rich pydantic jinja2 httpx pyyaml python-dotenv packaging
RUN a2enmod ssl headers passenger && a2dissite 000-default && useradd --create-home storefront
ENV PYTHONPATH=/repo/src PYTHONDONTWRITEBYTECODE=1
CMD ["python","/repo/scripts/hosting/check.py"]
