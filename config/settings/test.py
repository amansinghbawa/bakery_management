"""Test settings: fast password hashing."""
from config.settings.dev import *  # noqa: F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Run tasks in the test process; Django's test runner also swaps in the in-memory mail backend.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_BROKER_URL = "memory://"
