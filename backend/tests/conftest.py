import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-twiggy-genie-pytest-only-2026")
os.environ.setdefault("GEMINI_API_KEY", "")

import app.database as app_db
import app.main as app_main
import app.mcp_server.server as mcp_server_mod
import app.mcp_server.tools as mcp_tools_mod
from app.database import Base, get_db
from app.scripts.seed import seed_database

TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    future=True,
)


@event.listens_for(TEST_ENGINE, "connect")
def _enable_sqlite_fk(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=TEST_ENGINE, future=True
)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    # Point all app session factories at the isolated in-memory SQLite engine.
    app_db.engine = TEST_ENGINE
    app_db.SessionLocal = TestingSessionLocal
    app_main.engine = TEST_ENGINE
    app_main.SessionLocal = TestingSessionLocal
    mcp_server_mod.SessionLocal = TestingSessionLocal
    mcp_tools_mod.SessionLocal = TestingSessionLocal

    Base.metadata.create_all(bind=TEST_ENGINE)
    db = TestingSessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=TEST_ENGINE)


@pytest.fixture()
def db_session():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="session")
def client(setup_test_database):
    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app_main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app_main.app) as c:
        yield c
    app_main.app.dependency_overrides.clear()


def get_eval_token(client: TestClient, *, diet="veg", allergens=None, city="Pune", budget=500, address=None):
    payload = {
        "diet": diet,
        "allergens": allergens or [],
        "city": city,
        "budget": budget,
    }
    if address:
        payload["address"] = address
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]
    assert isinstance(token, str) and len(token) > 20
    return token


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
