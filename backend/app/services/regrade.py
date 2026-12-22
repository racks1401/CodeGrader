from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Assignment, RegradeDiff, RegradeRun, Submission, User, utcnow
from app.schemas import RegradeDiffOut, RegradeRunOut
from app.services.grading import NoTestCasesError, apply_outcome, build_grading_spec, grade_source


def serialize_regrade_run(run: RegradeRun) -> RegradeRunOut:
    return RegradeRunOut(
        id=run.id,
        assignment_id=run.assignment_id,
        triggered_by_id=run.triggered_by_id,
        triggered_by_name=run.triggered_by.name,
        reason=run.reason,
        total_submissions=run.total_submissions,
        changed_count=run.changed_count,
        created_at=run.created_at,
        diffs=[
            RegradeDiffOut(
                id=d.id,
                submission_id=d.submission_id,
                student_id=d.student_id,
                student_name=d.student.name,
                student_email=d.student.email,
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
    """Run every submission first and write at the end, so students can keep submitting meanwhile."""
    spec = build_grading_spec(assignment)
    if not spec.cases:
        raise NoTestCasesError("Add at least one test case before re-grading")
    jobs = [
        (row.id, row.language, row.source_code)
        for row in db.query(Submission.id, Submission.language, Submission.source_code)
        .filter(Submission.assignment_id == assignment.id)
        .order_by(Submission.id)
    ]
    db.commit()

    graded_at = utcnow()
    with ThreadPoolExecutor(max_workers=settings.max_concurrent_runs) as pool:
        outcomes = list(
            pool.map(lambda job: grade_source(spec, job[1], job[2], reject_when_full=False), jobs)
        )

    run = RegradeRun(
        assignment_id=assignment.id,
        triggered_by_id=triggered_by.id,
        reason=reason,
        total_submissions=len(jobs),
    )
    for (submission_id, _, _), outcome in zip(jobs, outcomes):
        sub = db.get(Submission, submission_id)
        if sub is None:
            continue
        before = (sub.status, sub.raw_score, sub.final_score)
        apply_outcome(db, assignment, sub, outcome, graded_at)
        after = (sub.status, sub.raw_score, sub.final_score)
        if before != after:
            run.diffs.append(
                RegradeDiff(
                    submission_id=sub.id,
                    student_id=sub.student_id,
                    old_status=before[0],
                    new_status=after[0],
                    old_raw_score=before[1],
                    new_raw_score=after[1],
                    old_final_score=before[2],
                    new_final_score=after[2],
                )
            )
    run.changed_count = len(run.diffs)
    db.add(run)
    db.commit()
    db.refresh(run)
    return run
