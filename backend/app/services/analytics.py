import csv
import io

from sqlalchemy.orm import Session

from app.models import Assignment, Course, Enrollment, Submission, SubmissionResult, TestCase
from app.schemas import AssignmentAnalyticsOut, GradebookEntryOut, TestCaseStatOut
from app.services.late_penalty import compute_effective_score


def build_gradebook_rows(db: Session, course: Course) -> list[GradebookEntryOut]:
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
                latest = subs[0]
                scored = [(compute_effective_score(s), s) for s in subs]
                best_effective, best_sub = max(scored, key=lambda pair: pair[0])
                latest_effective = compute_effective_score(latest)
                chosen_sub = best_sub if assignment.grading_policy == "best" else latest
                effective_score = best_effective if assignment.grading_policy == "best" else latest_effective

                entries.append(
                    GradebookEntryOut(
                        student_id=student.id,
                        student_name=student.name,
                        student_email=student.email,
                        assignment_id=assignment.id,
                        assignment_title=assignment.title,
                        grading_policy=assignment.grading_policy,
                        submission_count=len(subs),
                        raw_score=round(chosen_sub.raw_score, 2),
                        late_penalty_pct=round(chosen_sub.late_penalty_pct, 2),
                        final_score=round(chosen_sub.final_score, 2),
                        manual_adjustment_points=round(chosen_sub.manual_adjustment_points, 2),
                        effective_score=round(effective_score, 2),
                        best_score=round(best_effective, 2),
                        latest_score=round(latest_effective, 2),
                        max_score=round(chosen_sub.max_score, 2),
                        latest_status=latest.status,
                        latest_submitted_at=latest.submitted_at,
                    )
                )
            else:
                entries.append(
                    GradebookEntryOut(
                        student_id=student.id,
                        student_name=student.name,
                        student_email=student.email,
                        assignment_id=assignment.id,
                        assignment_title=assignment.title,
                        grading_policy=assignment.grading_policy,
                        submission_count=0,
                        raw_score=0.0,
                        late_penalty_pct=0.0,
                        final_score=0.0,
                        manual_adjustment_points=0.0,
                        effective_score=0.0,
                        best_score=0.0,
                        latest_score=0.0,
                        max_score=round(assignment.max_score, 2),
                        latest_status=None,
                        latest_submitted_at=None,
                    )
                )
    return entries


def export_gradebook_csv(rows: list[GradebookEntryOut]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "student_id",
        "student_name",
        "student_email",
        "assignment_id",
        "assignment_title",
        "grading_policy",
        "submission_count",
        "raw_score",
        "late_penalty_pct",
        "final_score",
        "manual_adjustment_points",
        "effective_score",
        "best_score",
        "latest_score",
        "max_score",
        "latest_status",
        "latest_submitted_at",
    ])
    for r in rows:
        writer.writerow([
            r.student_id,
            r.student_name,
            r.student_email,
            r.assignment_id,
            r.assignment_title,
            r.grading_policy,
            r.submission_count,
            r.raw_score,
            r.late_penalty_pct,
            r.final_score,
            r.manual_adjustment_points,
            r.effective_score,
            r.best_score,
            r.latest_score,
            r.max_score,
            r.latest_status or "",
            r.latest_submitted_at.isoformat() if r.latest_submitted_at else "",
        ])
    return buf.getvalue()


def build_assignment_analytics(db: Session, assignment: Assignment) -> AssignmentAnalyticsOut:
    total_submissions = (
        db.query(Submission).filter(Submission.assignment_id == assignment.id).count()
    )
    test_cases = (
        db.query(TestCase)
        .filter(TestCase.assignment_id == assignment.id)
        .order_by(TestCase.order_index, TestCase.id)
        .all()
    )

    stats: list[TestCaseStatOut] = []
    for tc in test_cases:
        results = (
            db.query(SubmissionResult)
            .filter(SubmissionResult.test_case_id == tc.id)
            .all()
        )
        total_runs = len(results)
        pass_c = sum(1 for r in results if r.status == "pass")
        fail_c = sum(1 for r in results if r.status == "fail")
        to_c = sum(1 for r in results if r.status == "timeout")
        re_c = sum(1 for r in results if r.status == "runtime_error")
        pass_rate = round((pass_c / total_runs) * 100.0, 2) if total_runs > 0 else 0.0
        avg_dur = round(sum(r.duration_ms for r in results) / total_runs, 2) if total_runs > 0 else 0.0

        stats.append(
            TestCaseStatOut(
                test_case_id=tc.id,
                name=tc.name,
                is_hidden=tc.is_hidden,
                points=tc.points,
                total_runs=total_runs,
                pass_count=pass_c,
                fail_count=fail_c,
                timeout_count=to_c,
                runtime_error_count=re_c,
                pass_rate_pct=pass_rate,
                avg_duration_ms=avg_dur,
            )
        )

    evaluated_stats = [s for s in stats if s.total_runs > 0]
    hardest = min(evaluated_stats, key=lambda s: s.pass_rate_pct) if evaluated_stats else None

    return AssignmentAnalyticsOut(
        assignment_id=assignment.id,
        assignment_title=assignment.title,
        total_submissions=total_submissions,
        hardest_test_case_name=hardest.name if hardest else None,
        hardest_test_pass_rate_pct=hardest.pass_rate_pct if hardest else None,
        test_stats=stats,
    )
