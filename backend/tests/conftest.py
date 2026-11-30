import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.seed import seed_database


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_codegrader.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    prev_auto_seed = settings.auto_seed
    settings.auto_seed = False
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        settings.auto_seed = prev_auto_seed
        app.dependency_overrides.clear()
        engine.dispose()
        if db_path.exists():
            os.remove(db_path)
