from fastapi import APIRouter

from app.config import settings
from app.runner.registry import RUNNERS
from app.schemas import LanguageOut, MetaOut

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health")
def health_check():
    return {"status": "ok", "app": settings.app_name}


@router.get("/meta", response_model=MetaOut)
def get_meta():
    return MetaOut(
        languages=[
            LanguageOut(id=r.language_id, label=r.label, available=r.is_available()) for r in RUNNERS.values()
        ],
        demo_accounts=settings.auto_seed,
        instructor_code_required=bool(settings.instructor_signup_code),
    )
