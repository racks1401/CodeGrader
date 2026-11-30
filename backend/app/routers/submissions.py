from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.auth import ensure_assignment_access, ensure_course_access, get_current_user, require_instructor
from app.config import settings
from app.database import get_db
from app.models import Assignment, Submission, SubmissionComment, User
from app.runner.registry import canonical_language
from app.schemas import (
    DryRunOut,
    GradebookEntryOut,
    ManualGradeUpdate,
    SubmissionCommentCreate,
    SubmissionCommentOut,
    SubmissionCreate,
    SubmissionOut,
)
from app.services.analytics import build_gradebook_rows, export_gradebook_csv
from app.services.grading import evaluate_submission, run_public_dry_run, serialize_submission
from app.services.late_penalty import HardCutoffExceededError, compute_effective_score

router = APIRouter(tags=["submissions"])


def _validate_submission_payload(assignment: Assignment, payload: SubmissionCreate) -> str:
    if len(payload.source_code.encode("utf-8")) > settings.max_source_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Source code exceeds {settings.max_source_bytes} bytes limit",
        )
    allowed = {
        canonical_language(lang)
        for lang in assignment.allowed_languages.split(",")
        if lang.strip()
    }
    language = canonical_language(payload.language)
    if language not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Language '{language}' is not allowed for this assignment (allowed: {sorted(allowed)})",
        )
    return language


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
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    language = _validate_submission_payload(assignment, payload)

    try:
        submission = evaluate_submission(
            db=db,
            assignment=assignment,
            student=current_user,
            language=language,
            source_code=payload.source_code,
        )
    except HardCutoffExceededError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return serialize_submission(submission, is_instructor=(current_user.role == "instructor"))


@router.post("/api/assignments/{assignment_id}/dry-run", response_model=DryRunOut)
def dry_run_public_tests(
    assignment_id: int,
    payload: SubmissionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    language = _validate_submission_payload(assignment, payload)
    return run_public_dry_run(
        db=db,
        assignment=assignment,
        language=language,
        source_code=payload.source_code,
    )


@router.get("/api/assignments/{assignment_id}/submissions", response_model=list[SubmissionOut])
def list_submissions(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assignment = ensure_assignment_access(db, assignment_id, current_user)
    query = db.query(Submission).filter(Submission.assignment_id == assignment.id)
    if current_user.role != "instructor":
        query = query.filter(Submission.student_id == current_user.id)
    submissions = query.order_by(Submission.submitted_at.desc(), Submission.id.desc()).all()
    is_inst = current_user.role == "instructor"
    return [serialize_submission(s, is_inst) for s in submissions]


@router.get("/api/submissions/{submission_id}", response_model=SubmissionOut)
def get_submission(
    submission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    submission = db.get(Submission, submission_id)
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    ensure_assignment_access(db, submission.assignment_id, current_user)
    if current_user.role != "instructor" and submission.student_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another student's submission")
    return serialize_submission(submission, is_instructor=(current_user.role == "instructor"))


@router.patch("/api/submissions/{submission_id}/manual-grade", response_model=SubmissionOut)
def update_manual_grade(
    submission_id: int,
    payload: ManualGradeUpdate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    submission = db.get(Submission, submission_id)
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    ensure_assignment_access(db, submission.assignment_id, instructor)

    if payload.manual_adjustment_points is not None:
        submission.manual_adjustment_points = payload.manual_adjustment_points

    if payload.clear_override:
        submission.override_score = None
        submission.override_reason = ""
    elif payload.override_score is not None:
        if not payload.override_reason.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="override_reason is required when overriding a score",
            )
        submission.override_score = payload.override_score
        submission.override_reason = payload.override_reason.strip()
    elif payload.override_reason.strip():
        submission.override_reason = payload.override_reason.strip()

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
    submission = db.get(Submission, submission_id)
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    ensure_assignment_access(db, submission.assignment_id, instructor)

    comment = SubmissionComment(
        submission_id=submission.id,
        author_id=instructor.id,
        line_number=payload.line_number,
        comment_text=payload.comment_text.strip(),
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
    submission = db.get(Submission, comment.submission_id)
    if submission:
        ensure_assignment_access(db, submission.assignment_id, instructor)
    db.delete(comment)
    db.commit()


@router.get("/api/courses/{course_id}/gradebook", response_model=list[GradebookEntryOut])
def get_course_gradebook(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, instructor)
    return build_gradebook_rows(db, course)


@router.get("/api/courses/{course_id}/gradebook/export")
def export_course_gradebook(
    course_id: int,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, instructor)
    rows = build_gradebook_rows(db, course)
    if format == "csv":
        csv_text = export_gradebook_csv(rows)
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{course.code}_gradebook.csv"'},
        )
    return [r.model_dump(mode="json") for r in rows]
