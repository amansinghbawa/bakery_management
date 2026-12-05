# syntax=docker/dockerfile:1
# Python 3.10 matches the tested local environment. It reached end of life in October 2026:
# moving to 3.12 is a tracked follow-up. Pin by digest for fully reproducible builds.
ARG PYTHON_IMAGE=python:3.10-slim-bookworm

# ---- builder: install dependencies into a virtualenv ----
FROM ${PYTHON_IMAGE} AS builder
ARG INSTALL_DEV=false
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY requirements.txt requirements-dev.txt ./
# Dev and test tools only when INSTALL_DEV=true (needed to run the tests in the container).
RUN if [ "$INSTALL_DEV" = "true" ]; then pip install -r requirements-dev.txt; \
    else pip install -r requirements.txt; fi

# ---- runtime: no build tools, non-root user ----
FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    DJANGO_SETTINGS_MODULE=config.settings.prod
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY . .
# Static files are collected at build time; dev settings need no secrets for this step.
# chmod: files keep their host modes on COPY. A checkout with owner-only modes (600) would
# leave /app unreadable for the non-root user, so make files readable and directories
# traversable for everyone, then mark the scripts executable.
RUN DJANGO_SETTINGS_MODULE=config.settings.dev python manage.py collectstatic --noinput -v 0 \
 && chmod -R a+rX /app \
 && chmod +x scripts/*.sh
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import sys, urllib.request; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/healthz/', timeout=4).status != 200)"
ENTRYPOINT ["scripts/entrypoint.sh"]
CMD ["gunicorn"]
