import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.auth import ensure_assignment_access, ensure_course_access, get_current_user, require_instructor
from app.config import settings
from app.database import get_db
from app.models import Assignment, RegradeRun, Submission, TestCase, User, utcnow
from app.schemas import (
    AssignmentAnalyticsOut,
    AssignmentCreate,
    AssignmentOut,
    AssignmentUpdate,
    RegradeRequest,
    RegradeRunOut,
    SimilarityComparisonOut,
    SimilarityPairOut,
    TestCaseCreate,
    TestCaseOut,
    TestCaseUpdate,
    check_cutoff,
)
from app.services.analytics import build_assignment_analytics
from app.services.grading import serialize_test_case
from app.services.regrade import regrade_assignment, serialize_regrade_run
from app.services.similarity import compare_submissions, compute_assignment_similarity
from app.services.zip_upload import import_test_cases_from_zip, next_order_index

router = APIRouter(tags=["assignments"])

_NULLABLE_FIELDS = {"due_at", "hard_cutoff_at", "max_attempts"}
_GRADING_FIELDS = {
    "time_limit_ms", "comparator_type", "float_epsilon", "due_at", "grace_minutes", "late_penalty_per_day_pct",
}


def _count_stale_submissions(db: Session, assignment: Assignment) -> int:
    if assignment.grading_changed_at is None:
        return 0
    return (
        db.query(Submission)
        .filter(
            Submission.assignment_id == assignment.id,
            or_(Submission.graded_at.is_(None), Submission.graded_at < assignment.grading_changed_at),
        )
        .count()
    )


def _serialize_assignment(db: Session, assignment: Assignment, is_instructor: bool) -> AssignmentOut:
    test_cases = sorted(assignment.test_cases, key=lambda tc: (tc.order_index, tc.id))
    return AssignmentOut(
        id=assignment.id,
        course_id=assignment.course_id,
        course_code=assignment.course.code,
        course_title=assignment.course.title,
        title=assignment.title,
        description=assignment.description,
        allowed_languages=assignment.allowed_languages.split(","),
        time_limit_ms=assignment.time_limit_ms,
        max_score=assignment.total_points,
        due_at=assignment.due_at,
        is_published=assignment.is_published,
        created_at=assignment.created_at,
        comparator_type=assignment.comparator_type,
        float_epsilon=assignment.float_epsilon,
        grace_minutes=assignment.grace_minutes,
        late_penalty_per_day_pct=assignment.late_penalty_per_day_pct,
        hard_cutoff_at=assignment.hard_cutoff_at,
        grading_policy=assignment.grading_policy,
        starter_code=json.loads(assignment.starter_code_json or "{}"),
        max_attempts=assignment.max_attempts,
        stale_submission_count=_count_stale_submissions(db, assignment) if is_instructor else 0,
        test_cases=[serialize_test_case(tc, is_instructor) for tc in test_cases],
    )


def _get_own_test_case(db: Session, test_case_id: int, instructor: User) -> TestCase:
    tc = db.get(TestCase, test_case_id)
    if not tc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test case not found")
    ensure_assignment_access(db, tc.assignment_id, instructor)
    return tc


@router.get("/api/courses/{course_id}/assignments", response_model=list[AssignmentOut])
def list_course_assignments(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_course_access(db, course_id, current_user)
    is_instructor = current_user.role == "instructor"
    query = db.query(Assignment).filter(Assignment.course_id == course_id)
    if not is_instructor:
        query = query.filter(Assignment.is_published.is_(True))
    return [_serialize_assignment(db, a, is_instructor) for a in query.order_by(Assignment.id)]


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
    fields = payload.model_dump(exclude={"allowed_languages", "starter_code", "test_cases"})
    assignment = Assignment(
        course_id=course_id,
        allowed_languages=",".join(payload.allowed_languages),
        starter_code_json=json.dumps(payload.starter_code),
        **fields,
    )
    for idx, tc in enumerate(payload.test_cases):
        data = tc.model_dump()
        data["order_index"] = idx if tc.order_index is None else tc.order_index
        assignment.test_cases.append(TestCase(**data))
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return _serialize_assignment(db, assignment, is_instructor=True)


@router.get("/api/assignments/{assignment_id}", response_model=AssignmentOut)
def get_assignment(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    return _serialize_assignment(db, assignment, is_instructor=(current_user.role == "instructor"))


@router.patch("/api/assignments/{assignment_id}", response_model=AssignmentOut)
def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    changes = {
        name: value
        for name, value in payload.model_dump(exclude_unset=True).items()
        if value is not None or name in _NULLABLE_FIELDS
    }
    try:
        check_cutoff(
            changes.get("due_at", assignment.due_at), changes.get("hard_cutoff_at", assignment.hard_cutoff_at)
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if "allowed_languages" in changes:
        changes["allowed_languages"] = ",".join(changes["allowed_languages"])
    if "starter_code" in changes:
        changes["starter_code_json"] = json.dumps(changes.pop("starter_code"))
    if any(getattr(assignment, name) != changes[name] for name in _GRADING_FIELDS & changes.keys()):
        assignment.grading_changed_at = utcnow()
    for name, value in changes.items():
        setattr(assignment, name, value)

    db.commit()
    db.refresh(assignment)
    return _serialize_assignment(db, assignment, is_instructor=True)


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
    data = payload.model_dump()
    if payload.order_index is None:
        data["order_index"] = next_order_index(assignment)
    tc = TestCase(assignment_id=assignment.id, **data)
    assignment.grading_changed_at = utcnow()
    db.add(tc)
    db.commit()
    db.refresh(tc)
    return serialize_test_case(tc, is_instructor=True)


@router.post(
    "/api/assignments/{assignment_id}/test-cases/upload-zip",
    response_model=list[TestCaseOut],
    status_code=status.HTTP_201_CREATED,
)
def upload_test_cases_zip(
    assignment_id: int,
    file: UploadFile = File(...),
    replace: bool = Form(default=False),
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    zip_bytes = file.file.read(settings.max_zip_bytes + 1)
    created = import_test_cases_from_zip(db, assignment, zip_bytes, replace_existing=replace)
    assignment.grading_changed_at = utcnow()
    db.commit()
    return [serialize_test_case(tc, is_instructor=True) for tc in created]


@router.patch("/api/test-cases/{test_case_id}", response_model=TestCaseOut)
def update_test_case(
    test_case_id: int,
    payload: TestCaseUpdate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    tc = _get_own_test_case(db, test_case_id, instructor)
    changes = payload.model_dump(exclude_none=True)
    if any(getattr(tc, name) != changes.get(name, getattr(tc, name)) for name in ("stdin_text", "expected_stdout", "points")):
        tc.assignment.grading_changed_at = utcnow()
    for name, value in changes.items():
        setattr(tc, name, value)
    db.commit()
    db.refresh(tc)
    return serialize_test_case(tc, is_instructor=True)


@router.delete("/api/test-cases/{test_case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test_case(
    test_case_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    tc = _get_own_test_case(db, test_case_id, instructor)
    tc.assignment.grading_changed_at = utcnow()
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
    return serialize_regrade_run(regrade_assignment(db, assignment, instructor, reason=payload.reason))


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
    return compute_assignment_similarity(db, assignment, min_similarity=min_similarity)


@router.get("/api/assignments/{assignment_id}/similarity/compare", response_model=SimilarityComparisonOut)
def compare_two_submissions(
    assignment_id: int,
    a: int = Query(),
    b: int = Query(),
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, instructor)
    first, second = db.get(Submission, a), db.get(Submission, b)
    if not first or not second or {first.assignment_id, second.assignment_id} != {assignment.id}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    if first.language != second.language:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Only submissions in the same language can be compared"
        )
    return compare_submissions(assignment, first, second)


@router.get("/api/assignments/{assignment_id}/analytics", response_model=AssignmentAnalyticsOut)
def get_assignment_analytics(
    assignment_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    return build_assignment_analytics(db, ensure_assignment_access(db, assignment_id, instructor))
