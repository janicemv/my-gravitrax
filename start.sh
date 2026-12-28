#!/bin/sh
# Sets everything up the first time, then serves the app at http://localhost:8000
set -e
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  for candidate in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
      "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      python=$candidate
      break
    fi
  done
  if [ -z "$python" ]; then
    echo "Python 3.10 or newer is required. Get it at https://www.python.org/downloads/ and run this again."
    exit 1
  fi
  "$python" -m venv .venv
fi

.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if [ ! -f .env ]; then
  key=$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(50))')
  (umask 077 && printf 'DEBUG=True\nSECRET_KEY=%s\n' "$key" > .env)
fi
.venv/bin/python manage.py migrate --verbosity 0
.venv/bin/python manage.py load_catalog
exec .venv/bin/python manage.py runserver "$@"
