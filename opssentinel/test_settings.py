"""Portable application tests. PostgreSQL integrity and locking tests run in CI."""
from .settings import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
