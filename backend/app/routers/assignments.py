import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth import ensure_assignment_access, ensure_course_access, get_current_user, require_instructor
from app.database import get_db
from app.models import Assignment, RegradeRun, TestCase, User
from app.runner.registry import canonical_language
from app.schemas import (
    AssignmentAnalyticsOut,
    AssignmentCreate,
    AssignmentOut,
    AssignmentUpdate,
    RegradeRequest,
    RegradeRunOut,
    SimilarityPairOut,
    TestCaseCreate,
    TestCaseOut,
    TestCaseUpdate,
)
from app.services.analytics import build_assignment_analytics
from app.services.grading import serialize_test_case
from app.services.regrade import regrade_assignment, serialize_regrade_run
from app.services.similarity import compute_assignment_similarity
from app.services.zip_upload import import_test_cases_from_zip

router = APIRouter(tags=["assignments"])


def _parse_starter_code(raw: str) -> dict[str, str]:
    try:
        parsed = json.loads(raw or "{}")
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items()}
    except json.JSONDecodeError:
        pass
    return {}


def _serialize_assignment(assignment: Assignment, is_instructor: bool) -> AssignmentOut:
    langs = [canonical_language(lang) for lang in assignment.allowed_languages.split(",") if lang.strip()]
    return AssignmentOut(
        id=assignment.id,
        course_id=assignment.course_id,
        title=assignment.title,
        description=assignment.description,
        allowed_languages=langs or ["python"],
        time_limit_ms=assignment.time_limit_ms,
        max_score=assignment.max_score,
        due_at=assignment.due_at,
        is_published=assignment.is_published,
        created_at=assignment.created_at,
        comparator_type=assignment.comparator_type,
        float_epsilon=assignment.float_epsilon,
        grace_minutes=assignment.grace_minutes,
        late_penalty_per_day_pct=assignment.late_penalty_per_day_pct,
        hard_cutoff_at=assignment.hard_cutoff_at,
        grading_policy=assignment.grading_policy,
        starter_code=_parse_starter_code(assignment.starter_code_json),
        test_cases=[serialize_test_case(tc, is_instructor) for tc in assignment.test_cases],
    )


@router.get("/api/courses/{course_id}/assignments", response_model=list[AssignmentOut])
def list_course_assignments(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_course_access(db, course_id, current_user)
    query = db.query(Assignment).filter(Assignment.course_id == course_id)
    if current_user.role != "instructor":
        query = query.filter(Assignment.is_published.is_(True))
    assignments = query.order_by(Assignment.id).all()
    is_inst = current_user.role == "instructor"
    return [_serialize_assignment(a, is_inst) for a in assignments]


@router.post(
    "/api/courses/{course_id}/assignments",
    response_model=AssignmentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_assignment(
    course_id: int,
    payload: AssignmentCreate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    ensure_course_access(db, course_id, instructor)
    langs = ",".join(
        dict.fromkeys(canonical_language(lang) for lang in payload.allowed_languages if lang.strip())
    ) or "python"
    starter_clean = {canonical_language(k): v for k, v in payload.starter_code.items()}

    assignment = Assignment(
        course_id=course_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        allowed_languages=langs,
        time_limit_ms=payload.time_limit_ms,
        max_score=payload.max_score,
        due_at=payload.due_at,
        is_published=payload.is_published,
        comparator_type=payload.comparator_type,
        float_epsilon=payload.float_epsilon,
        grace_minutes=payload.grace_minutes,
        late_penalty_per_day_pct=payload.late_penalty_per_day_pct,
        hard_cutoff_at=payload.hard_cutoff_at,
        grading_policy=payload.grading_policy,
        starter_code_json=json.dumps(starter_clean),
    )
    db.add(assignment)
    db.flush()

    for idx, tc in enumerate(payload.test_cases):
        db.add(
            TestCase(
                assignment_id=assignment.id,
                name=tc.name.strip(),
                stdin_text=tc.stdin_text,
                expected_stdout=tc.expected_stdout,
                is_hidden=tc.is_hidden,
                points=tc.points,
                order_index=tc.order_index if tc.order_index else idx,
            )
        )

    db.commit()
    db.refresh(assignment)
    return _serialize_assignment(assignment, is_instructor=True)


@router.get("/api/assignments/{assignment_id}", response_model=AssignmentOut)
def get_assignment(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    return _serialize_assignment(assignment, is_instructor=(current_user.role == "instructor"))


@router.patch("/api/assignments/{assignment_id}", response_model=AssignmentOut)
def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    if payload.title is not None:
        assignment.title = payload.title.strip()
    if payload.description is not None:
        assignment.description = payload.description.strip()
    if payload.allowed_languages is not None:
        assignment.allowed_languages = ",".join(
            dict.fromkeys(canonical_language(lang) for lang in payload.allowed_languages if lang.strip())
        ) or "python"
    if payload.time_limit_ms is not None:
        assignment.time_limit_ms = payload.time_limit_ms
    if payload.max_score is not None:
        assignment.max_score = payload.max_score
    if payload.due_at is not None:
        assignment.due_at = payload.due_at
    if payload.is_published is not None:
        assignment.is_published = payload.is_published
    if payload.comparator_type is not None:
        assignment.comparator_type = payload.comparator_type
    if payload.float_epsilon is not None:
        assignment.float_epsilon = payload.float_epsilon
    if payload.grace_minutes is not None:
        assignment.grace_minutes = payload.grace_minutes
    if payload.late_penalty_per_day_pct is not None:
        assignment.late_penalty_per_day_pct = payload.late_penalty_per_day_pct
    if payload.hard_cutoff_at is not None:
        assignment.hard_cutoff_at = payload.hard_cutoff_at
    if payload.grading_policy is not None:
        assignment.grading_policy = payload.grading_policy
    if payload.starter_code is not None:
        starter_clean = {canonical_language(k): v for k, v in payload.starter_code.items()}
        assignment.starter_code_json = json.dumps(starter_clean)

    db.commit()
    db.refresh(assignment)
    return _serialize_assignment(assignment, is_instructor=True)


@router.delete("/api/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assignment(
    assignment_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    db.delete(assignment)
    db.commit()


@router.post(
    "/api/assignments/{assignment_id}/test-cases",
    response_model=TestCaseOut,
    status_code=status.HTTP_201_CREATED,
)
def add_test_case(
    assignment_id: int,
    payload: TestCaseCreate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    tc = TestCase(
        assignment_id=assignment.id,
        name=payload.name.strip(),
        stdin_text=payload.stdin_text,
        expected_stdout=payload.expected_stdout,
        is_hidden=payload.is_hidden,
        points=payload.points,
        order_index=payload.order_index,
    )
    db.add(tc)
    db.commit()
    db.refresh(tc)
    return serialize_test_case(tc, is_instructor=True)


@router.post(
    "/api/assignments/{assignment_id}/test-cases/upload-zip",
    response_model=list[TestCaseOut],
    status_code=status.HTTP_201_CREATED,
)
async def upload_test_cases_zip(
    assignment_id: int,
    file: UploadFile = File(...),
    replace: bool = Form(default=False),
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    raw_bytes = await file.read()
    created = import_test_cases_from_zip(db, assignment, raw_bytes, replace_existing=replace)
    return [serialize_test_case(tc, is_instructor=True) for tc in created]


@router.patch("/api/test-cases/{test_case_id}", response_model=TestCaseOut)
def update_test_case(
    test_case_id: int,
    payload: TestCaseUpdate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    tc = db.get(TestCase, test_case_id)
    if not tc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test case not found")
    ensure_assignment_access(db, tc.assignment_id, instructor)

    if payload.name is not None:
        tc.name = payload.name.strip()
    if payload.stdin_text is not None:
        tc.stdin_text = payload.stdin_text
    if payload.expected_stdout is not None:
        tc.expected_stdout = payload.expected_stdout
    if payload.is_hidden is not None:
        tc.is_hidden = payload.is_hidden
    if payload.points is not None:
        tc.points = payload.points
    if payload.order_index is not None:
        tc.order_index = payload.order_index

    db.commit()
    db.refresh(tc)
    return serialize_test_case(tc, is_instructor=True)


@router.delete("/api/test-cases/{test_case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test_case(
    test_case_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    tc = db.get(TestCase, test_case_id)
    if not tc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test case not found")
    ensure_assignment_access(db, tc.assignment_id, instructor)
    db.delete(tc)
    db.commit()


@router.post("/api/assignments/{assignment_id}/regrade", response_model=RegradeRunOut)
def trigger_regrade(
    assignment_id: int,
    payload: RegradeRequest = RegradeRequest(),
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    run = regrade_assignment(db, assignment, instructor, reason=payload.reason.strip())
    return serialize_regrade_run(run)


@router.get("/api/assignments/{assignment_id}/regrade-runs", response_model=list[RegradeRunOut])
def list_regrade_runs(
    assignment_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    runs = (
        db.query(RegradeRun)
        .filter(RegradeRun.assignment_id == assignment.id)
        .order_by(RegradeRun.created_at.desc(), RegradeRun.id.desc())
        .all()
    )
    return [serialize_regrade_run(r) for r in runs]


@router.get("/api/assignments/{assignment_id}/similarity", response_model=list[SimilarityPairOut])
def get_assignment_similarity(
    assignment_id: int,
    min_similarity: float = Query(default=0.0, ge=0.0, le=1.0),
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    return compute_assignment_similarity(db, assignment.id, min_similarity=min_similarity)


@router.get("/api/assignments/{assignment_id}/analytics", response_model=AssignmentAnalyticsOut)
def get_assignment_analytics(
    assignment_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    return build_assignment_analytics(db, assignment)
