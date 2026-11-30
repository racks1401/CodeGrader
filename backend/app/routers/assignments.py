from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import ensure_assignment_access, ensure_course_access, get_current_user, require_instructor
from app.database import get_db
from app.models import Assignment, TestCase, User
from app.schemas import (
    AssignmentCreate,
    AssignmentOut,
    AssignmentUpdate,
    TestCaseCreate,
    TestCaseOut,
    TestCaseUpdate,
)
from app.services.grading import serialize_test_case

router = APIRouter(tags=["assignments"])


def _serialize_assignment(assignment: Assignment, is_instructor: bool) -> AssignmentOut:
    langs = [lang.strip() for lang in assignment.allowed_languages.split(",") if lang.strip()]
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
    langs = ",".join(lang.strip().lower() for lang in payload.allowed_languages if lang.strip()) or "python"
    assignment = Assignment(
        course_id=course_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        allowed_languages=langs,
        time_limit_ms=payload.time_limit_ms,
        max_score=payload.max_score,
        due_at=payload.due_at,
        is_published=payload.is_published,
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
            lang.strip().lower() for lang in payload.allowed_languages if lang.strip()
        ) or "python"
    if payload.time_limit_ms is not None:
        assignment.time_limit_ms = payload.time_limit_ms
    if payload.max_score is not None:
        assignment.max_score = payload.max_score
    if payload.due_at is not None:
        assignment.due_at = payload.due_at
    if payload.is_published is not None:
        assignment.is_published = payload.is_published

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
