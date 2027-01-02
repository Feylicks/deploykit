# Node.js and Laravel preview

Both launchers call the same Python CLI. They are local packages in this checkout. No registry account or release is necessary. Use a trusted checkout and Python 3.11 or later. In a POSIX shell, from your application directory, set DK to the absolute repository path.

```sh
DK=/absolute/path/to/deploykit
python3 -m venv "$DK/.venv"
"$DK/.venv/bin/python" -m pip install "$DK"
export DEPLOYKIT_PYTHON="$DK/.venv/bin/python"
```

On Windows use the absolute path to the virtual environment's Scripts/python.exe for DEPLOYKIT_PYTHON. Keep the virtual environment outside the application build context. The commands below install development tools locally. Local path dependencies require the same paths on each development machine. To keep application manifests unchanged, use the Python CLI directly or install the launchers in a separate tooling directory and invoke their absolute paths from the application.

## Node.js

```sh
npm install --save-dev --install-links "$DK/launchers/npm"
npx --no-install deploykit init --framework nodejs --domain app.example.org
npx --no-install deploykit doctor --category nodejs
npx --no-install deploykit deploy --dry-run
```

Use npm with a committed package-lock.json and a start script. The Node 24 container installs production dependencies with lifecycle scripts disabled, then runs npm start as node. Listen on 0.0.0.0 and PORT 8000. Return HTTP 200 on /health/ or customize healthcheck.path. Set NODE_ENV=production in .env. See examples/node for a small working application. Build TypeScript or frontend assets before deploying. Check the generated allowlist for needed files. Native add-ons requiring install scripts need separate review.

## Laravel

```sh
composer config repositories.deploykit path "$DK/launchers/composer"
composer require --dev 'feylicks/deploykit:@dev'
vendor/bin/deploykit init --framework laravel --domain app.example.org
vendor/bin/deploykit doctor --category laravel
vendor/bin/deploykit deploy --dry-run
```

Tested with Laravel 12, PHP 8.3 and Apache. Provide artisan, public/index.php, composer.lock, storage and bootstrap/cache. Build frontend assets before deployment. Composer plugins, scripts and development dependencies are disabled in the image. Review any required package discovery or extra extensions. Apache serves only public and routes missing paths through index.php. The default health route is /up.

Set APP_ENV=production, APP_DEBUG=false and a stable, securely generated APP_KEY in .env. Configure your database before init. For SQLite set DB_CONNECTION=sqlite and DB_DATABASE=/app/data/database.sqlite to use the named volume. External databases must already exist. Back up the database and storage separately before migrations. Review migration code and output in staging before using --approve-migrations. Laravel migrations can run application code even in pretend mode. Use --skip-migrations for a deployment without migrations.

## Deployment boundary

Initialization detects manage.py first, then artisan, then package.json. Use --framework to disambiguate. Run doctor without a category for environment and security checks. Only use --live in trusted projects. Set additional mandatory variable names in deploykit.yml under required. Restrict .env to the owner. Avoid Compose interpolation in secrets and verify the effective environment privately.

Use generate docker and generate compose to inspect files. Compose binds loopback port 8000. Configure a TLS reverse proxy and the public health URL before an approved deployment. Review build contexts for secrets and test the application's actual routes. A dry run displays a plan without starting services. These previews support Docker Compose. Direct Passenger and systemd deployment, Django repairs, database transfers and automatic source rollback are outside this preview.
