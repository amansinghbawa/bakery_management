#!/bin/sh
# Waits for the database, runs migrations when RUN_MIGRATIONS=1, then starts the command.
set -eu

python - <<'PY'
import os, sys, time
import django
django.setup()
from django.db import connection
from django.db.utils import OperationalError

deadline = time.monotonic() + int(os.environ.get("DB_WAIT_SECONDS", "60"))
while True:
    try:
        connection.ensure_connection()
        break
    except OperationalError as exc:
        if time.monotonic() > deadline:
            sys.exit(f"database not reachable: {exc}")
        print("waiting for database...", flush=True)
        time.sleep(1)
PY

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    python manage.py migrate --noinput
fi

if [ "${1:-}" = "gunicorn" ]; then
    shift
    # Trust X-Forwarded-* headers only from the configured proxies (design.md 5.2).
    # The access log uses the path without the query string, so verification tokens are not logged.
    exec gunicorn config.wsgi:application \
        --bind 0.0.0.0:8000 \
        --workers "${GUNICORN_WORKERS:-3}" \
        --access-logfile - \
        --access-logformat '%(h)s %(t)s "%(m)s %(U)s %(H)s" %(s)s %(B)s %(L)ss' \
        ${TRUSTED_PROXY_CIDRS:+--forwarded-allow-ips "$TRUSTED_PROXY_CIDRS"} \
        "$@"
fi
exec "$@"
