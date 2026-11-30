from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


def _build_engine(database_url: str) -> Engine:
    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    eng = create_engine(database_url, connect_args=connect_args, future=True)
    if database_url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return eng


engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def ensure_schema_migrations(target_engine: Engine) -> None:
    """Add V2 columns cleanly to existing SQLite tables if created under V1."""
    Base.metadata.create_all(bind=target_engine)
    inspector = inspect(target_engine)

    migrations: dict[str, list[tuple[str, str]]] = {
        "assignments": [
            ("comparator_type", "VARCHAR(40) NOT NULL DEFAULT 'whitespace_normalized'"),
            ("float_epsilon", "FLOAT NOT NULL DEFAULT 1e-6"),
            ("grace_minutes", "INTEGER NOT NULL DEFAULT 0"),
            ("late_penalty_per_day_pct", "FLOAT NOT NULL DEFAULT 0.0"),
            ("hard_cutoff_at", "DATETIME"),
            ("grading_policy", "VARCHAR(20) NOT NULL DEFAULT 'best'"),
            ("starter_code_json", "TEXT NOT NULL DEFAULT '{}'"),
        ],
        "submissions": [
            ("raw_score", "FLOAT NOT NULL DEFAULT 0.0"),
            ("late_penalty_pct", "FLOAT NOT NULL DEFAULT 0.0"),
            ("final_score", "FLOAT NOT NULL DEFAULT 0.0"),
            ("is_late", "BOOLEAN NOT NULL DEFAULT 0"),
            ("late_days", "INTEGER NOT NULL DEFAULT 0"),
            ("manual_adjustment_points", "FLOAT NOT NULL DEFAULT 0.0"),
            ("override_score", "FLOAT"),
            ("override_reason", "TEXT NOT NULL DEFAULT ''"),
        ],
        "submission_results": [
            ("output_truncated", "BOOLEAN NOT NULL DEFAULT 0"),
            ("peak_memory_kb", "INTEGER NOT NULL DEFAULT 0"),
        ],
    }

    with target_engine.begin() as conn:
        for table_name, cols in migrations.items():
            if not inspector.has_table(table_name):
                continue
            existing = {c["name"] for c in inspector.get_columns(table_name)}
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
