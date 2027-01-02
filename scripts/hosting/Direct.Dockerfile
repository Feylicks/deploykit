FROM deploykit-hosting-test:010
RUN apt-get update && apt-get install -y --no-install-recommends php-fpm php-cli php-xml php-mbstring php-sqlite3 unzip && rm -rf /var/lib/apt/lists/* && a2enmod proxy_fcgi && mkdir -p /run/php && ln -s /usr/sbin/php-fpm* /usr/local/bin/php-fpm
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer
COPY --from=node:24-bookworm-slim /usr/local/bin/node /usr/bin/node
COPY --from=node:24-bookworm-slim /usr/local/lib/node_modules/npm /usr/lib/node_modules/npm
RUN ln -s /usr/lib/node_modules/npm/bin/npm-cli.js /usr/bin/npm
USER storefront
RUN composer create-project laravel/laravel /home/storefront/fixture "^12.0" --no-dev --no-scripts --no-plugins --no-interaction --prefer-dist
USER root
