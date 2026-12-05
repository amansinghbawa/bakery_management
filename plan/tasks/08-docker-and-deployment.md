# 08. Docker and Deployment

**Goal:** a hardened image, a Compose stack for development and production, and documented commands for running the app and the tests in containers.

**Depends on:** 01, 07
**Branches:** `chore/docker`, `chore/security-scan` (scan config is in task 07)

## Subtasks

- [x] 8.1 `Dockerfile`: multi-stage build, slim base, pinned Python and dependencies, non-root user, gunicorn with `GUNICORN_WORKERS`, `forwarded_allow_ips` from `TRUSTED_PROXY_CIDRS`.
- [x] 8.2 `.dockerignore`: `.env`, `.idea/`, `.git/`, `*.docx`, `db.sqlite3`, `ai-artifacts/` (if not needed at runtime).
- [x] 8.3 `docker-compose.yml`: `web`, `db` (Postgres 16), `redis` (password set, no host port), `cron` (daily cleanup), `mailpit` (dev profile only).
- [x] 8.4 Entrypoint waits for the database, runs `migrate`, and then starts gunicorn.
- [x] 8.5 `HEALTHCHECK` in the image and healthchecks in Compose.
- [x] 8.6 `.env.example` lists every variable in `design.md` section 4.
- [x] 8.7 Production overrides: `DEBUG=0`, secure cookies, HSTS, no Mailpit.
- [x] 8.8 Test command runs inside the container: `docker compose run --rm web python manage.py test`.

## Acceptance

- `docker compose up -d` gives a healthy `web` container within 60 seconds.
- Migrations run once on first start.
- The test suite passes inside the container.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T8-01 | manual | `docker build` | Succeeds |
| T8-02 | manual | `docker run --rm <image> id -u` | Non-zero |
| T8-03 | manual | `docker compose up -d`, then `docker compose ps` | `web` healthy within 60 s |
| T8-04 | manual | `curl localhost:8000/healthz/` | 200 |
| T8-05 | manual | `docker compose port redis 6379` | No published port |
| T8-06 | manual | Dev stack: Mailpit UI on 8025; prod profile: Mailpit absent | As stated |
| T8-07 | manual | Start the stack twice | Migrations applied on first start; second start makes no changes |
| T8-08 | manual | Prod profile response headers | HSTS and `X-Frame-Options: DENY` present |
| T8-09 | manual | Cron service runs cleanup commands (trigger once manually) | Commands exit 0 |
| T8-10 | manual | `docker run --rm <image> ls -a /app` | No `.env` or `.idea` |
| T8-11 | manual | `docker compose run --rm web python manage.py test` | Passes |

## Notes

- Docker is not available in the AI sandbox, so T8-01 to T8-11 still need a run on a machine with Docker. Checked without Docker (rerun on the full app after tasks 03 to 07):
  - `docker compose config` (Compose v2.40.3) for dev and prod: services, published ports (8000, and 8025 in dev only), no db or redis ports, missing secrets rejected.
  - Image startup path with gunicorn: entrypoint waits for the database (exit 1 with a clear message when unreachable), migrations on first start and none on the second, `/healthz/` 200, the `HEALTHCHECK` command exits 0, static files served by WhiteNoise, `cron.sh --once` exits 0.
  - Prod settings: HSTS, `X-Frame-Options: DENY`, `nosniff`, HTTP redirected to HTTPS except `/healthz/`.
- `requirements.txt` holds runtime packages (now with gunicorn and psycopg). `requirements-dev.txt` adds test and scan tools; the image installs it only when `INSTALL_DEV=true`.
- Throttle rates now read `THROTTLE_*` variables, matching `design.md` section 4.
- `.env` must not use inline comments: django-environ keeps them as part of the value.
- Python 3.10 reached end of life in October 2026. It matches the tested environment; moving to 3.12 is a follow-up. Pin base images by digest for reproducible builds.
- `mailpit` uses the `latest` tag (dev only).
- Gunicorn's access log uses the path without the query string, so verification tokens never reach access logs (task 07.5).
- `.env.example` now sets the inventory and order settings (`INVENTORY_LOW_STOCK_THRESHOLD`, `IDEMPOTENCY_WINDOW_HOURS`, `ORDER_MAX_LINES`, `ORDER_MAX_QTY_PER_LINE`).

## Review checklist

- [ ] No secrets in the image or in Compose files (values come from `.env`).
- [ ] Redis and Postgres are not reachable from outside the Compose network in production.
- [ ] Image runs as non-root, with no build tools in the final stage.
