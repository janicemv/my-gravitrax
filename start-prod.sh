#!/bin/sh
# Used by the Dockerfile: prepares the database, then serves the app.
set -e
python manage.py migrate --noinput
python manage.py createcachetable
python manage.py load_catalog
exec gunicorn config.wsgi \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-2}" --threads 4 \
  --worker-tmp-dir /dev/shm --no-control-socket \
  --access-logfile - --error-logfile -
