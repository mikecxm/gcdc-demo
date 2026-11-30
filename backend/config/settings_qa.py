"""Isolated QA database; never connects to the development database."""
import os

from .settings import *  # noqa: F403

DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": ":memory:",
}}
# PostgreSQL is required to certify row locking under concurrent requests.
# All connection variables deliberately use a separate QA_ prefix.
if os.environ.get("QA_DB_NAME"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["QA_DB_NAME"],
        "USER": os.environ.get("QA_DB_USER", "postgres"),
        "PASSWORD": os.environ.get("QA_DB_PASSWORD", ""),
        "HOST": os.environ.get("QA_DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("QA_DB_PORT", "5432"),
    }}
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
ARTICLE_PDF_STORAGE_BACKEND = "local"
