#!/bin/sh
# Prepare the Symfony application, then start the main process.
set -e

# Compile the configuration for prod and apply the database migrations.
php bin/console cache:clear --no-warmup
php bin/console cache:warmup
php bin/console doctrine:migrations:migrate --no-interaction --allow-no-migration
chown -R www-data:www-data var

exec "$@"
