# 01. Project Setup

**Status:** Implemented, pending review (1.12 open)

**Goal:** a runnable Django project with settings split by environment, DRF defaults, the common error shape, pagination, Redis cache configuration, Mailpit email configuration, and a health check.

**Depends on:** none
**Branch:** `chore/bootstrap`

## Subtasks

- [x] 1.1 Create the project layout from `design.md` section 2: `config/`, `common/`, and empty app packages.
- [x] 1.2 Add `.gitignore` (`.env`, `.idea/`, `db.sqlite3`, `__pycache__/`, `*.docx`).
- [x] 1.3 Add `requirements.txt` with pinned versions: Django 5.2 LTS, DRF, `djangorestframework-simplejwt`, `django-environ`, `redis`, `whitenoise`, `time-machine`, `hypothesis`, `ruff`, `bandit`, `pip-audit`.
- [x] 1.4 Split settings into `base.py`, `dev.py`, `prod.py`. Add `env_int`, `env_bool`, and `env_list` helpers.
- [x] 1.5 Set `DEFAULT_PERMISSION_CLASSES` to `IsAuthenticated`, and set the pagination class (page size 20, maximum 100).
- [x] 1.6 Implement `common/exceptions.py` with the error shape `{"error": {"code", "message", "details"}}`. Unhandled errors return `server_error` without a traceback.
- [x] 1.7 Implement `common/pagination.py`, `common/decimals.py` (`quantize_money` with `ROUND_HALF_UP`), and `common/models.py` (`TimeStampedModel`).
- [x] 1.8 Configure `CACHES` (Redis default, `local` fallback), `BUSINESS_TIMEZONE`, and `USE_TZ = True`.
- [x] 1.9 Configure email: SMTP to `mailpit` in dev, locmem in tests, provider settings from env in prod.
- [x] 1.10 Add `/healthz/`, which checks database connectivity only.
- [x] 1.11 Configure `ruff` in `pyproject.toml` or `setup.cfg`.
- [ ] 1.12 Remove the PyCharm template `main.py`, after confirming with the owner.

## Acceptance

- `python manage.py check` passes with both `dev` and `prod` settings.
- `python manage.py runserver` starts, and `/healthz/` returns 200.
- `python manage.py test` runs (an empty suite is acceptable at this stage).

## Notes from implementation

- `accounts.User` is created here as a stub (migration `0001_initial`). Task 02 adds the fields in migration `0002`. `AUTH_USER_MODEL` must be set before the first migration, so the stub belongs in this task.
- `whitenoise` was added so the admin serves its static files in containers.
- `/healthz/` is exempt from HTTPS redirect in prod, so container health checks over plain HTTP succeed.
- Unknown URLs and unhandled errors return the common JSON shape through `handler404` and `handler500`.
- Current tests: 12, all passing (`python manage.py test`). Ruff is clean.
- Open: 1.12 (removing the PyCharm `main.py`) is waiting for confirmation.

## Test cases

| ID | Layer | Case | Expected |
|---|---|---|---|
| T1-01 | unit | Prod settings loaded without `DJANGO_SECRET_KEY` | `ImproperlyConfigured` raised |
| T1-02 | unit | `DJANGO_ALLOWED_HOSTS=a.com,b.com` | Parsed to a two-item list |
| T1-03 | api | Request to an unknown URL | 404, body `error.code` = `not_found` |
| T1-04 | api | Test-only view raises an unhandled exception | 500, `error.code` = `server_error`, no traceback in body |
| T1-05 | api | `/healthz/` with database reachable | 200 |
| T1-06 | api | `/healthz/` with database connection mocked to fail | 503 |
| T1-07 | api | List endpoint with no `page_size` | 20 items per page |
| T1-08 | api | List endpoint with `page_size=500` | Clamped to 100 |
| T1-09 | unit | `quantize_money(Decimal("2.345"))` and `Decimal("2.344")` | `2.35` and `2.34` |
| T1-09b | unit | `quantize_money(2.345)` with a float | `TypeError` |
| T1-10 | unit | Test settings email backend | `locmem` |
| T1-11 | unit | Prod settings cache backend | Redis backend, prefix `bakery` |

## Review checklist

- [ ] Prod settings fail fast on missing secrets.
- [ ] `DEBUG` defaults to off outside dev.
- [ ] No duplicated settings between base, dev, and prod.
- [ ] Error shape is identical for every error path.
