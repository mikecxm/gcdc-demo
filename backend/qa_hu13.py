"""Run HU13 on an isolated database and generate the Informe 2 HTML evidence."""
import argparse
import os
from pathlib import Path
from uuid import uuid4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--postgres-local", action="store_true", help="Use local .env PostgreSQL credentials for a separate test database")
    parser.add_argument("--e2e", action="store_true", help="Include Selenium browser tests")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    os.chdir(root)
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings_qa"
    os.environ.setdefault("SE_CACHE_PATH", str(root.parent / ".qa-local" / "selenium"))
    if args.postgres_local:
        from decouple import Config, RepositoryEnv

        config = Config(RepositoryEnv(str(root / ".env")))
        host = config("DB_HOST", default="localhost")
        if host not in ("localhost", "127.0.0.1", "::1"):
            parser.error("--postgres-local only accepts a local PostgreSQL host")
        os.environ.update(
            QA_DB_NAME="gcdc_hu13_qa", QA_DB_HOST=host,
            QA_DB_USER=config("DB_USER", default="postgres"),
            QA_DB_PASSWORD=config("DB_PASSWORD", default=""),
            QA_DB_PORT=config("DB_PORT", default="5432"),
        )
    import pytest

    paths = ["apps/reviews/tests"]
    if args.e2e:
        paths.append("tests_e2e/test_hu13_evaluation_consensus.py")
    return pytest.main(paths + ["--ds=config.settings_qa", "-v",
                               "-p", "no:cacheprovider",
                               f"--basetemp=qa-results/tmp-{uuid4().hex}",
                               "--html=qa-results/hu13/informe2.html", "--self-contained-html"])


if __name__ == "__main__":
    raise SystemExit(main())
