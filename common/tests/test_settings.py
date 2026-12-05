"""Settings checks run in a subprocess, so each module imports with its own environment."""
import json
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

BASE_DIR = Path(__file__).resolve().parents[2]
PROD_ENV = {"DATABASE_URL": "sqlite:////tmp/prod-test.sqlite3", "DJANGO_ALLOWED_HOSTS": "a.com"}


def run_settings(module, extra_env=None, drop=()):
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env.update(extra_env or {})
    env["PYTHONPATH"] = str(BASE_DIR)
    code = (
        "import importlib, json, sys; m = importlib.import_module(sys.argv[1]); "
        "print(json.dumps({'allowed_hosts': m.ALLOWED_HOSTS, 'email_backend': m.EMAIL_BACKEND, "
        "'cache': m.CACHES['default']['BACKEND'], 'debug': m.DEBUG}))"
    )
    return subprocess.run(
        [sys.executable, "-c", code, module], cwd=BASE_DIR, env=env, capture_output=True, text=True
    )


class SettingsTests(SimpleTestCase):
    def test_prod_without_secret_key_fails_fast(self):  # T1-01
        result = run_settings(
            "config.settings.prod",
            extra_env={**PROD_ENV, "DJANGO_SECRET_KEY": ""},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImproperlyConfigured", result.stderr)

    def test_allowed_hosts_parsed_from_env(self):  # T1-02
        result = run_settings(
            "config.settings.prod",
            extra_env={**PROD_ENV, "DJANGO_SECRET_KEY": "x" * 50,
                       "DJANGO_ALLOWED_HOSTS": "a.com,b.com"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["allowed_hosts"], ["a.com", "b.com"])

    def test_test_settings_use_locmem_email(self):  # T1-10
        result = run_settings("config.settings.test")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout)["email_backend"],
            "django.core.mail.backends.locmem.EmailBackend",
        )

    def test_prod_cache_is_redis(self):  # T1-11
        result = run_settings(
            "config.settings.prod",
            extra_env={**PROD_ENV, "DJANGO_SECRET_KEY": "x" * 50},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout)["cache"], "django.core.cache.backends.redis.RedisCache"
        )
