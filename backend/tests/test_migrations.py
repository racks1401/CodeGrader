from sqlalchemy import text

from app.database import _build_engine, ensure_schema_migrations


def test_first_version_database_keeps_its_scores(tmp_path):
    engine = _build_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE submissions (id INTEGER PRIMARY KEY, assignment_id INTEGER, student_id INTEGER, "
            "language TEXT, source_code TEXT, status TEXT, total_score FLOAT, max_score FLOAT, "
            "compile_error_excerpt TEXT, submitted_at DATETIME)"
        ))
        conn.execute(text(
            "INSERT INTO submissions VALUES (1, 1, 1, 'python', 'x', 'partial', 70, 100, '', '2026-01-01 10:00:00')"
        ))
    ensure_schema_migrations(engine)
    ensure_schema_migrations(engine)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT raw_score, final_score, graded_at FROM submissions")).one()
    assert tuple(row) == (70, 70, "2026-01-01 10:00:00")
    engine.dispose()
