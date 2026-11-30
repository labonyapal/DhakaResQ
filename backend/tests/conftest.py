import os
import tempfile

import pytest

# API tests use an isolated SQLite file by default. Set ERC_TEST_DATABASE_URL to an *empty*
# PostgreSQL database (e.g. .../erc_test) to run the same tests against PostgreSQL.
_DB = os.path.join(tempfile.mkdtemp(prefix="erc_test_"), "test.db")
os.environ["ERC_DATABASE_URL"] = os.environ.get("ERC_TEST_DATABASE_URL", f"sqlite:///{_DB}")
os.environ.setdefault("ERC_SOLVER_TIME_LIMIT_S", "2")
os.environ.setdefault("ERC_MC_MAX_ITERATIONS", "2000")


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c
