FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssl default-libmysqlclient-dev gcc pkg-config postgresql-client mariadb-client && rm -rf /var/lib/apt/lists/*
RUN pip install --disable-pip-version-check django~=5.2.0 mysqlclient "psycopg[binary]" aiosmtpd typer rich pydantic jinja2 httpx pyyaml python-dotenv pytest paramiko
ENV PYTHONPATH=/repo/src PYTHONDONTWRITEBYTECODE=1
WORKDIR /tmp
COPY --from=mysql:8.4@sha256:40cbe63f35f4ebcf8261d4bf3eceabce8a7d0043fef38b36315206a0c91a60ea /usr/bin/mysql /usr/bin/mysqldump /usr/local/bin/
COPY --from=mysql:8.4@sha256:40cbe63f35f4ebcf8261d4bf3eceabce8a7d0043fef38b36315206a0c91a60ea /usr/lib64/libncurses.so.6* /usr/local/lib/
RUN ldconfig && mysql --version && mysqldump --version
RUN pip install --disable-pip-version-check "celery[redis]"
