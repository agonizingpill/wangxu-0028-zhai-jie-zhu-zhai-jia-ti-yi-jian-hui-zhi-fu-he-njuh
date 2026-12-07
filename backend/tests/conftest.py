import os
import sys
from pathlib import Path

# Environment must be configured before any backend module is imported.
TEST_DSN = os.environ.setdefault(
    "TEST_DATABASE_URL",
    "postgresql://wangxu@127.0.0.1:18107/wangxu_test",
)
os.environ.setdefault("DATABASE_URL", TEST_DSN)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("PROJECT_ID", "wangxu-test")
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-0123456789")
os.environ["SEED_DEMO"] = "false"

import fakeredis  # noqa: E402
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402
import pytest  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


@pytest.fixture(scope="session", autouse=True)
def _redis_stub():
    from core import readiness  # noqa: E402
    readiness.cache = fakeredis.FakeStrictRedis()
    yield


@pytest.fixture()
def conn():
    with psycopg.connect(TEST_DSN, row_factory=dict_row, autocommit=True) as admin:
        admin.execute("DROP SCHEMA public CASCADE")
        admin.execute("CREATE SCHEMA public")
    from core.bootstrap import migrate  # noqa: E402
    migrate()
    with psycopg.connect(TEST_DSN, row_factory=dict_row) as connection:
        yield connection
        connection.rollback()


@pytest.fixture()
def client(conn):
    from core.passwords import encode_password  # noqa: E402
    with conn.transaction():
        users = (
            ("admin", "admin"), ("operator", "operator"),
            ("viewer", "viewer"), ("reviewer1", "reviewer"), ("reviewer2", "reviewer"),
        )
        for username, role in users:
            conn.execute(
                "INSERT INTO users(username,password,role) VALUES (%s,%s,%s)",
                (username, encode_password(f"pw-{username}"), role),
            )

    from fastapi.testclient import TestClient  # noqa: E402
    from main import app  # noqa: E402
    with TestClient(app) as test_client:
        test_client.tokens = {}
        for username, _role in users:
            resp = test_client.post("/auth/login", json={
                "username": username, "password": f"pw-{username}"})
            assert resp.status_code == 200, resp.text
            test_client.tokens[username] = resp.json()["access_token"]
        test_client.hdr = lambda username: {
            "Authorization": f"Bearer {test_client.tokens[username]}"}
        yield test_client
