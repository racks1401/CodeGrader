import os
import secrets
from pathlib import Path

from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    app_name: str = "CodeGrader"
    database_url: str = f"sqlite:///{(BASE_DIR / 'codegrader.db').as_posix()}"
    jwt_secret: str = ""
    jwt_secret_file: Path = BASE_DIR / ".jwt_secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    instructor_signup_code: str = ""
    default_time_limit_ms: int = 2000
    compile_timeout_ms: int = 15000
    max_output_bytes: int = 65536
    max_memory_mb: int = 256
    max_source_bytes: int = 131072
    max_stdin_bytes: int = 65536
    max_zip_bytes: int = 5 * 1024 * 1024
    max_concurrent_runs: int = max(2, (os.cpu_count() or 2) // 2)
    max_queued_runs: int = 60
    sandbox_user: str = ""
    frontend_dist_dir: Path = PROJECT_ROOT / "frontend" / "dist"
    auto_seed: bool = True

    model_config = {
        "env_prefix": "CODEGRADER_",
        "env_file": BASE_DIR / ".env",
        "extra": "ignore",
    }


def _load_or_create_secret(path: Path) -> str:
    try:
        with open(path, "x", encoding="utf-8") as fh:
            os.chmod(path, 0o600)
            fh.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
    return path.read_text(encoding="utf-8").strip()


settings = Settings()
if not settings.jwt_secret:
    settings.jwt_secret = _load_or_create_secret(settings.jwt_secret_file)
