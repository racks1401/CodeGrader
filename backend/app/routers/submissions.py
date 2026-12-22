from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.auth import ensure_assignment_access, ensure_course_access, get_current_user, require_instructor
from app.config import settings
from app.database import get_db
from app.models import Assignment, Submission, SubmissionComment, User
from app.runner.registry import canonical_language
from app.schemas import (
    CustomRunOut,
    CustomRunRequest,
    DryRunOut,
    GradebookEntryOut,
    ManualGradeUpdate,
    SubmissionCommentCreate,
    SubmissionCommentOut,
    SubmissionCreate,
    SubmissionOut,
    SubmissionSummaryOut,
)
from app.services.analytics import (
    build_gradebook_rows,
    export_gradebook_csv,
    export_gradebook_grid,
    list_submission_summaries,
)
from app.services.grading import evaluate_submission, run_custom_input, run_sample_tests, serialize_submission
from app.services.late_penalty import compute_effective_score
from app.services.run_queue import one_run_per_user

router = APIRouter(tags=["submissions"])


def _validate_code(assignment: Assignment, payload: SubmissionCreate) -> str:
    if len(payload.source_code.encode("utf-8", "replace")) > settings.max_source_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Source code exceeds {settings.max_source_bytes} bytes limit",
        )
    allowed = assignment.allowed_languages.split(",")
    language = canonical_language(payload.language)
    if language not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{language}' is not allowed for this assignment, use {', '.join(allowed)}",
        )
    return language


def _ensure_attempts_left(db: Session, assignment: Assignment, student: User) -> None:
    if assignment.max_attempts is None:
        return
    used = (
        db.query(Submission)
        .filter(
            Submission.assignment_id == assignment.id,
            Submission.student_id == student.id,
            Submission.status != "compile_error",
        )
        .count()
    )
    if used >= assignment.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You have used all {assignment.max_attempts} attempts",
        )


def _get_submission(db: Session, submission_id: int, user: User) -> Submission:
    submission = db.get(Submission, submission_id)
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    ensure_assignment_access(db, submission.assignment_id, user)
    if user.role != "instructor" and submission.student_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another student's submission")
    return submission


@router.post(
    "/api/assignments/{assignment_id}/submissions",
    response_model=SubmissionOut,
    status_code=status.HTTP_201_CREATED,
)
def submit_solution(
    assignment_id: int,
    payload: SubmissionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    submitted_at = datetime.now(timezone.utc)
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    if current_user.role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students submit for a grade, use the test run to check a solution",
        )
    language = _validate_code(assignment, payload)
    with one_run_per_user(current_user.id):
        _ensure_attempts_left(db, assignment, current_user)
        submission = evaluate_submission(
            db, assignment, current_user, language, payload.source_code, submitted_at
        )
    return serialize_submission(submission, is_instructor=False)


@router.post("/api/assignments/{assignment_id}/dry-run", response_model=DryRunOut)
def dry_run_public_tests(
    assignment_id: int,
    payload: SubmissionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    language = _validate_code(assignment, payload)
    with one_run_per_user(current_user.id):
        return run_sample_tests(
            db, assignment, language, payload.source_code, include_hidden=current_user.role == "instructor"
        )


@router.post("/api/assignments/{assignment_id}/run", response_model=CustomRunOut)
def run_with_custom_input(
    assignment_id: int,
    payload: CustomRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    language = _validate_code(assignment, payload)
    if len(payload.stdin_text.encode("utf-8", "replace")) > settings.max_stdin_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Input exceeds {settings.max_stdin_bytes} bytes limit",
        )
    with one_run_per_user(current_user.id):
        return run_custom_input(db, assignment, language, payload.source_code, payload.stdin_text)


@router.get("/api/assignments/{assignment_id}/submissions", response_model=list[SubmissionSummaryOut])
def list_submissions(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    own_id = None if current_user.role == "instructor" else current_user.id
    return list_submission_summaries(db, assignment.id, student_id=own_id)


@router.get("/api/submissions/{submission_id}", response_model=SubmissionOut)
def get_submission(
    submission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    submission = _get_submission(db, submission_id, current_user)
    return serialize_submission(submission, is_instructor=(current_user.role == "instructor"))


@router.patch("/api/submissions/{submission_id}/manual-grade", response_model=SubmissionOut)
def update_manual_grade(
    submission_id: int,
    payload: ManualGradeUpdate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    submission = _get_submission(db, submission_id, instructor)
    if payload.override_score is not None and not payload.clear_override and not payload.override_reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Give a reason when overriding a score",
        )

    if payload.manual_adjustment_points is not None:
        submission.manual_adjustment_points = payload.manual_adjustment_points
    if payload.clear_override:
        submission.override_score = None
        submission.override_reason = ""
    elif payload.override_score is not None:
        submission.override_score = payload.override_score
    if payload.override_reason:
        submission.override_reason = payload.override_reason

    submission.total_score = compute_effective_score(submission)
    db.commit()
    db.refresh(submission)
    return serialize_submission(submission, is_instructor=True)


@router.post(
    "/api/submissions/{submission_id}/comments",
    response_model=SubmissionCommentOut,
    status_code=status.HTTP_201_CREATED,
)
def add_submission_comment(
    submission_id: int,
    payload: SubmissionCommentCreate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    submission = _get_submission(db, submission_id, instructor)
    line_count = submission.source_code.count("\n") + 1
    if payload.line_number > line_count:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"This submission has only {line_count} lines"
        )
    comment = SubmissionComment(
        submission_id=submission.id,
        author_id=instructor.id,
        line_number=payload.line_number,
        comment_text=payload.comment_text,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return SubmissionCommentOut(
        id=comment.id,
        submission_id=comment.submission_id,
        author_id=comment.author_id,
        author_name=instructor.name,
        line_number=comment.line_number,
        comment_text=comment.comment_text,
        created_at=comment.created_at,
    )


@router.delete("/api/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_submission_comment(
    comment_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    comment = db.get(SubmissionComment, comment_id)
    if not comment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    _get_submission(db, comment.submission_id, instructor)
    db.delete(comment)
    db.commit()


@router.get("/api/courses/{course_id}/my-grades", response_model=list[GradebookEntryOut])
def get_my_grades(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, current_user)
    return build_gradebook_rows(db, course, student_id=current_user.id)


@router.get("/api/courses/{course_id}/gradebook", response_model=list[GradebookEntryOut])
def get_course_gradebook(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    return build_gradebook_rows(db, ensure_course_access(db, course_id, instructor))


@router.get("/api/courses/{course_id}/gradebook/export")
def export_course_gradebook(
    course_id: int,
    format: str = Query(default="csv", pattern="^(csv|grid|json)$"),
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, instructor)
    rows = build_gradebook_rows(db, course)
    if format == "json":
        return [r.model_dump(mode="json", exclude={"marks"}) for r in rows]
    text = export_gradebook_grid(rows) if format == "grid" else export_gradebook_csv(rows)
    filename = "".join(ch if ch.isascii() and ch.isalnum() else "_" for ch in course.code)
    return Response(
        content=text.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}_gradebook.csv"'},
    )
