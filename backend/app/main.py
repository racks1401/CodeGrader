from contextlib import asynccontextmanager
from pathlib import Path

import anyio.to_thread
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import SessionLocal, engine, ensure_schema_migrations
from app.models import Course
from app.routers import assignments, auth, courses, meta, submissions
from app.runner.base import RunnerUnavailableError
from app.seed import seed_database
from app.services.grading import NoTestCasesError
from app.services.late_penalty import HardCutoffExceededError
from app.services.run_queue import GraderBusyError


def _fill_missing_join_codes(db) -> None:
    for course in db.query(Course).filter(Course.join_code.is_(None)).all():
        course.join_code = courses.new_join_code(db)
        db.flush()
    db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Requests waiting for a grading slot hold a thread, so keep spare ones for everything else.
    anyio.to_thread.current_default_thread_limiter().total_tokens = settings.max_queued_runs + 60
    ensure_schema_migrations(engine)
    with SessionLocal() as db:
        if settings.auto_seed:
            seed_database(db)
        _fill_missing_join_codes(db)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_ERROR_STATUS = {
    HardCutoffExceededError: 400,
    NoTestCasesError: 400,
    GraderBusyError: 429,
    RunnerUnavailableError: 503,
}


async def _handle_domain_error(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=_ERROR_STATUS[type(exc)], content={"detail": str(exc)})


async def _handle_invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    messages = []
    for error in exc.errors():
        field = next((str(part) for part in reversed(error["loc"]) if isinstance(part, str)), "")
        text = error["msg"].removeprefix("Value error, ")
        messages.append(text if field in ("", "body") else f"{field.replace('_', ' ')}: {text}")
    return JSONResponse(status_code=422, content={"detail": "; ".join(dict.fromkeys(messages))})


app.add_exception_handler(RequestValidationError, _handle_invalid_request)
for error_type in _ERROR_STATUS:
    app.add_exception_handler(error_type, _handle_domain_error)

for module in (meta, auth, courses, assignments, submissions):
    app.include_router(module.router)


def _mount_frontend(application: FastAPI, dist_dir: Path) -> None:
    if not dist_dir.exists():
        return
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        application.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = (dist_dir / full_path).resolve()
        if full_path and candidate.is_file() and dist_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        index_file = dist_dir / "index.html"
        if index_file.is_file():
            return FileResponse(index_file, headers={"Cache-Control": "no-cache"})
        raise HTTPException(status_code=404, detail="Frontend build not found")


_mount_frontend(app, settings.frontend_dist_dir)
