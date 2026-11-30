from sqlalchemy.orm import Session

from app.models import Assignment, RegradeDiff, RegradeRun, Submission, User
from app.schemas import RegradeDiffOut, RegradeRunOut
from app.services.grading import reevaluate_existing_submission


def serialize_regrade_run(run: RegradeRun) -> RegradeRunOut:
    return RegradeRunOut(
        id=run.id,
        assignment_id=run.assignment_id,
        triggered_by_id=run.triggered_by_id,
        triggered_by_name=run.triggered_by.name if run.triggered_by else "Instructor",
        reason=run.reason,
        total_submissions=run.total_submissions,
        changed_count=run.changed_count,
        created_at=run.created_at,
        diffs=[
            RegradeDiffOut(
                id=d.id,
                submission_id=d.submission_id,
                student_id=d.student_id,
                student_name=d.student.name if d.student else "Student",
                student_email=d.student.email if d.student else "",
                old_status=d.old_status,
                new_status=d.new_status,
                old_raw_score=d.old_raw_score,
                new_raw_score=d.new_raw_score,
                old_final_score=d.old_final_score,
                new_final_score=d.new_final_score,
            )
            for d in run.diffs
        ],
    )


def regrade_assignment(
    db: Session,
    assignment: Assignment,
    triggered_by: User,
    reason: str = "Test suite updated",
) -> RegradeRun:
    submissions = (
        db.query(Submission)
        .filter(Submission.assignment_id == assignment.id)
        .order_by(Submission.id)
        .all()
    )

    run = RegradeRun(
        assignment_id=assignment.id,
        triggered_by_id=triggered_by.id,
        reason=reason,
        total_submissions=len(submissions),
        changed_count=0,
    )
    db.add(run)
    db.flush()

    changed = 0
    for sub in submissions:
        old_status = sub.status
        old_raw = sub.raw_score
        old_final = sub.final_score

        reevaluate_existing_submission(db, assignment, sub)

        if (
            old_status != sub.status
            or abs(old_raw - sub.raw_score) > 1e-6
            or abs(old_final - sub.final_score) > 1e-6
        ):
            changed += 1
            db.add(
                RegradeDiff(
                    regrade_run_id=run.id,
                    submission_id=sub.id,
                    student_id=sub.student_id,
                    old_status=old_status,
                    new_status=sub.status,
                    old_raw_score=old_raw,
                    new_raw_score=sub.raw_score,
                    old_final_score=old_final,
                    new_final_score=sub.final_score,
                )
            )

    run.changed_count = changed
    db.commit()
    db.refresh(run)
    return run
