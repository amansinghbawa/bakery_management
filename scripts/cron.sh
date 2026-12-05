#!/bin/sh
# Daily cleanup (design.md 5.3). CRON_UTC_TIME defaults to 21:30 UTC, which is 03:00 Asia/Kolkata.
# Run once by hand: docker compose run --rm cron scripts/cron.sh --once
set -u
RUN_AT="${CRON_UTC_TIME:-21:30}"

run_cleanup() {
    echo "cleanup start $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    python manage.py flushexpiredtokens || return 1
    # Added by task 05; skipped until the command exists.
    if python manage.py help expire_idempotency_keys >/dev/null 2>&1; then
        python manage.py expire_idempotency_keys || return 1
    fi
    echo "cleanup done"
}

if [ "${1:-}" = "--once" ]; then
    run_cleanup
    exit $?
fi

while true; do
    now=$(date -u +%s)
    target=$(date -u -d "today $RUN_AT" +%s)
    [ "$target" -le "$now" ] && target=$(date -u -d "tomorrow $RUN_AT" +%s)
    echo "next cleanup in $((target - now)) seconds"
    sleep $((target - now))
    run_cleanup || echo "cleanup failed" >&2
done
