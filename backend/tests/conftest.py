import os
from pathlib import Path
import shutil
import tempfile

_TEST_DIR = Path(tempfile.mkdtemp(prefix="cg_tests_"))
os.environ["CODEGRADER_DATABASE_URL"] = f"sqlite:///{(_TEST_DIR / 'app.db').as_posix()}"
os.environ["CODEGRADER_JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256"
os.environ["CODEGRADER_AUTO_SEED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import Base, _build_engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_database  # noqa: E402
from app.services import login_throttle  # noqa: E402


@pytest.fixture(scope="session")
def seeded_db(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("seed") / "seed.db"
    engine = _build_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(bind=engine)
    with sessionmaker(bind=engine)() as db:
        seed_database(db)
    engine.dispose()
    return path


@pytest.fixture()
def client(tmp_path: Path, seeded_db: Path):
    db_path = tmp_path / "test.db"
    shutil.copy(seeded_db, db_path)
    engine = _build_engine(f"sqlite:///{db_path.as_posix()}")
    TestingSession = sessionmaker(bind=engine, autoflush=False)

    def override_get_db():
        with TestingSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    login_throttle._failures.clear()
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


@pytest.fixture()
def login(client):
    def _login(who: str) -> dict[str, str]:
        password = "instructor123" if who == "instructor" else "student123"
        resp = client.post("/api/auth/login", json={"email": f"{who}@codegrader.edu", "password": password})
        assert resp.status_code == 200
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    return _login


def pytest_unconfigure():
    shutil.rmtree(_TEST_DIR, ignore_errors=True)
