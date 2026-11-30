from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import ensure_assignment_access, ensure_course_access, get_current_user, require_instructor
from app.config import settings
from app.database import get_db
from app.models import Assignment, Enrollment, Submission, User
from app.schemas import GradebookEntryOut, SubmissionCreate, SubmissionOut
from app.services.grading import evaluate_submission, serialize_submission

router = APIRouter(tags=["submissions"])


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
    if len(payload.source_code.encode("utf-8")) > settings.max_source_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Source code exceeds {settings.max_source_bytes} bytes limit",
        )
    allowed = {lang.strip().lower() for lang in assignment.allowed_languages.split(",") if lang.strip()}
    language = payload.language.strip().lower()
    if language not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Language '{language}' is not allowed for this assignment (allowed: {sorted(allowed)})",
        )

    submission = evaluate_submission(
        db=db,
        assignment=assignment,
        student=current_user,
        language=language,
        source_code=payload.source_code,
    )
    return serialize_submission(submission, is_instructor=(current_user.role == "instructor"))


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


@router.get("/api/courses/{course_id}/gradebook", response_model=list[GradebookEntryOut])
def get_course_gradebook(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, instructor)
    enrollments = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course.id)
        .order_by(Enrollment.id)
        .all()
    )
    assignments = (
        db.query(Assignment)
        .filter(Assignment.course_id == course.id)
        .order_by(Assignment.id)
        .all()
    )

    entries: list[GradebookEntryOut] = []
    for enrollment in enrollments:
        student = enrollment.student
        for assignment in assignments:
            subs = (
                db.query(Submission)
                .filter(
                    Submission.assignment_id == assignment.id,
                    Submission.student_id == student.id,
                )
                .order_by(Submission.submitted_at.desc(), Submission.id.desc())
                .all()
            )
            if subs:
                best_score = max(s.total_score for s in subs)
                latest = subs[0]
                latest_score = latest.total_score
                latest_status = latest.status
                latest_submitted_at = latest.submitted_at
                max_score = latest.max_score
            else:
                best_score = 0.0
                latest_score = 0.0
                latest_status = None
                latest_submitted_at = None
                max_score = assignment.max_score

            entries.append(
                GradebookEntryOut(
                    student_id=student.id,
                    student_name=student.name,
                    student_email=student.email,
                    assignment_id=assignment.id,
                    assignment_title=assignment.title,
                    submission_count=len(subs),
                    best_score=round(best_score, 2),
                    latest_score=round(latest_score, 2),
                    max_score=round(max_score, 2),
                    latest_status=latest_status,
                    latest_submitted_at=latest_submitted_at,
                )
            )
    return entries
