"""Disposable, file-backed SQLite settings for local public-schedule load QA."""
from pathlib import Path

from .settings_qa import *  # noqa: F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "qa-results" / "hu18" / "load-test.sqlite3",  # noqa: F405
    }
}
