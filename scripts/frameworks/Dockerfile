FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends php-cli php-xml php-mbstring php-sqlite3 unzip git && rm -rf /var/lib/apt/lists/*
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer
COPY --from=node:24-bookworm-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:24-bookworm-slim /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm
RUN pip install typer rich pydantic jinja2 httpx pyyaml python-dotenv packaging
WORKDIR /tmp
