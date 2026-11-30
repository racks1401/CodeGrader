from pathlib import Path
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    app_name: str = "CodeGrader — Automated Grading Portal"
    database_url: str = f"sqlite:///{(BASE_DIR / 'codegrader.db').as_posix()}"
    jwt_secret: str = "dev-secret-change-in-production-codegrader-2026"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    default_time_limit_ms: int = 2000
    compile_timeout_ms: int = 10000
    max_output_bytes: int = 65536
    max_memory_mb: int = 256
    max_source_bytes: int = 131072
    max_zip_bytes: int = 5 * 1024 * 1024
    frontend_dist_dir: Path = PROJECT_ROOT / "frontend" / "dist"
    auto_seed: bool = True

    model_config = {"env_prefix": "CODEGRADER_", "extra": "ignore"}


settings = Settings()
