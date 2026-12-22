from collections import defaultdict
import csv
import io
from statistics import mean, median

from sqlalchemy import case, func
from sqlalchemy.orm import Session, defer, joinedload

from app.models import Assignment, Course, Enrollment, Submission, SubmissionResult, TestCase
from app.schemas import (
    AssignmentAnalyticsOut,
    GradebookEntryOut,
    SubmissionSummaryOut,
    TestCaseStatOut,
    TestMarkOut,
)
from app.services.late_penalty import compute_effective_score

_CSV_FIELDS = [
    "student_id", "student_name", "student_email", "assignment_id", "assignment_title", "grading_policy",
    "submission_count", "raw_score", "late_penalty_pct", "final_score", "manual_adjustment_points",
    "effective_score", "best_score", "latest_score", "max_score", "latest_status", "latest_submitted_at",
]


def load_marks(db: Session, submission_ids: list[int]) -> dict[int, list[TestMarkOut]]:
    marks: dict[int, list[TestMarkOut]] = defaultdict(list)
    for start in range(0, len(submission_ids), 500):
        rows = (
            db.query(SubmissionResult.submission_id, SubmissionResult.status, TestCase.name, TestCase.is_hidden)
            .join(TestCase, TestCase.id == SubmissionResult.test_case_id)
            .filter(SubmissionResult.submission_id.in_(submission_ids[start : start + 500]))
            .order_by(TestCase.order_index, TestCase.id)
        )
        for row in rows:
            marks[row.submission_id].append(
                TestMarkOut(name=row.name, status=row.status, is_hidden=row.is_hidden)
            )
    return marks


def list_submission_summaries(
    db: Session, assignment_id: int, student_id: int | None = None
) -> list[SubmissionSummaryOut]:
    query = (
        db.query(Submission)
        .options(defer(Submission.source_code), joinedload(Submission.student))
        .filter(Submission.assignment_id == assignment_id)
        .order_by(Submission.submitted_at.desc(), Submission.id.desc())
    )
    if student_id is not None:
        query = query.filter(Submission.student_id == student_id)
    submissions = query.all()
    marks = load_marks(db, [s.id for s in submissions])
    return [
        SubmissionSummaryOut(
            id=s.id,
            assignment_id=s.assignment_id,
            student_id=s.student_id,
            student_name=s.student.name,
            student_email=s.student.email,
            language=s.language,
            status=s.status,
            total_score=compute_effective_score(s),
            max_score=s.max_score,
            late_penalty_pct=s.late_penalty_pct,
            is_late=s.is_late,
            late_days=s.late_days,
            has_override=s.override_score is not None,
            comment_count=len(s.comments),
            submitted_at=s.submitted_at,
            marks=marks[s.id],
        )
        for s in submissions
    ]


def pick_graded_submission(assignment: Assignment, newest_first: list[Submission]) -> Submission:
    if assignment.grading_policy == "best":
        return max(newest_first, key=compute_effective_score)
    return newest_first[0]


def build_gradebook_rows(
    db: Session, course: Course, student_id: int | None = None
) -> list[GradebookEntryOut]:
    enrollments = (
        db.query(Enrollment)
        .options(joinedload(Enrollment.student))
        .filter(Enrollment.course_id == course.id)
        .order_by(Enrollment.id)
    )
    if student_id is not None:
        enrollments = enrollments.filter(Enrollment.student_id == student_id)
    assignments = (
        db.query(Assignment)
        .filter(Assignment.course_id == course.id, Assignment.is_published.is_(True))
        .order_by(Assignment.id)
        .all()
    )

    submissions = (
        db.query(Submission)
        .options(defer(Submission.source_code))
        .filter(Submission.assignment_id.in_([a.id for a in assignments]))
        .order_by(Submission.submitted_at.desc(), Submission.id.desc())
    )
    if student_id is not None:
        submissions = submissions.filter(Submission.student_id == student_id)
    attempts: dict[tuple[int, int], list[Submission]] = defaultdict(list)
    for sub in submissions:
        attempts[(sub.student_id, sub.assignment_id)].append(sub)
    chosen = {
        (student, a.id): pick_graded_submission(a, attempts[(student, a.id)])
        for a in assignments
        for student in {key[0] for key in list(attempts) if key[1] == a.id}
    }
    marks = load_marks(db, [s.id for s in chosen.values()])

    entries: list[GradebookEntryOut] = []
    for enrollment in enrollments:
        student = enrollment.student
        for assignment in assignments:
            subs = attempts.get((student.id, assignment.id), [])
            graded = chosen.get((student.id, assignment.id))
            entries.append(
                GradebookEntryOut(
                    student_id=student.id,
                    student_name=student.name,
                    student_email=student.email,
                    assignment_id=assignment.id,
                    assignment_title=assignment.title,
                    grading_policy=assignment.grading_policy,
                    submission_id=graded.id if graded else None,
                    submission_count=len(subs),
                    raw_score=graded.raw_score if graded else 0.0,
                    late_penalty_pct=graded.late_penalty_pct if graded else 0.0,
                    final_score=graded.final_score if graded else 0.0,
                    manual_adjustment_points=graded.manual_adjustment_points if graded else 0.0,
                    effective_score=compute_effective_score(graded) if graded else 0.0,
                    best_score=max((compute_effective_score(s) for s in subs), default=0.0),
                    latest_score=compute_effective_score(subs[0]) if subs else 0.0,
                    max_score=graded.max_score if graded else assignment.total_points,
                    latest_status=subs[0].status if subs else None,
                    latest_submitted_at=subs[0].submitted_at if subs else None,
                    marks=marks[graded.id] if graded else [],
                )
            )
    return entries


def _csv_safe(value: object) -> object:
    """Spreadsheets run cells that start with these characters as formulas."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _write_csv(rows: list[list[object]]) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows([_csv_safe(cell) for cell in row] for row in rows)
    return buf.getvalue()


def export_gradebook_csv(rows: list[GradebookEntryOut]) -> str:
    table: list[list[object]] = [list(_CSV_FIELDS)]
    for row in rows:
        data = row.model_dump(mode="json")
        table.append(["" if data[name] is None else data[name] for name in _CSV_FIELDS])
    return _write_csv(table)


def export_gradebook_grid(rows: list[GradebookEntryOut]) -> str:
    """One line per student and one column per assignment, the shape most LMS imports expect."""
    titles = {r.assignment_id: f"{r.assignment_title} ({r.max_score:g})" for r in rows}
    students: dict[int, dict[int, GradebookEntryOut]] = defaultdict(dict)
    for r in rows:
        students[r.student_id][r.assignment_id] = r
    table: list[list[object]] = [["student_name", "student_email", *titles.values(), "total", "out_of"]]
    for cells in students.values():
        first = next(iter(cells.values()))
        table.append([
            first.student_name,
            first.student_email,
            *(cells[aid].effective_score if cells[aid].submission_id else "" for aid in titles),
            round(sum(c.effective_score for c in cells.values()), 2),
            round(sum(c.max_score for c in cells.values()), 2),
        ])
    return _write_csv(table)


def build_assignment_analytics(db: Session, assignment: Assignment) -> AssignmentAnalyticsOut:
    def count_status(name: str):
        return func.sum(case((SubmissionResult.status == name, 1), else_=0))

    per_test = {
        row.test_case_id: row
        for row in db.query(
            SubmissionResult.test_case_id,
            func.count().label("runs"),
            count_status("pass").label("passed"),
            count_status("fail").label("failed"),
            count_status("timeout").label("timeouts"),
            count_status("runtime_error").label("errors"),
            func.avg(SubmissionResult.duration_ms).label("avg_ms"),
        )
        .join(TestCase, TestCase.id == SubmissionResult.test_case_id)
        .filter(TestCase.assignment_id == assignment.id)
        .group_by(SubmissionResult.test_case_id)
    }
    stats: list[TestCaseStatOut] = []
    for tc in sorted(assignment.test_cases, key=lambda t: (t.order_index, t.id)):
        row = per_test.get(tc.id)
        stats.append(
            TestCaseStatOut(
                test_case_id=tc.id,
                name=tc.name,
                is_hidden=tc.is_hidden,
                points=tc.points,
                total_runs=row.runs if row else 0,
                pass_count=row.passed if row else 0,
                fail_count=row.failed if row else 0,
                timeout_count=row.timeouts if row else 0,
                runtime_error_count=row.errors if row else 0,
                pass_rate_pct=round(100.0 * row.passed / row.runs, 2) if row else 0.0,
                avg_duration_ms=round(row.avg_ms, 2) if row else 0.0,
            )
        )
    hardest = min((s for s in stats if s.total_runs), key=lambda s: s.pass_rate_pct, default=None)

    submissions = (
        db.query(Submission)
        .options(defer(Submission.source_code))
        .filter(Submission.assignment_id == assignment.id)
        .order_by(Submission.submitted_at.desc(), Submission.id.desc())
        .all()
    )
    by_student: dict[int, list[Submission]] = defaultdict(list)
    status_counts: dict[str, int] = defaultdict(int)
    for sub in submissions:
        by_student[sub.student_id].append(sub)
        status_counts[sub.status] += 1

    percents: list[float] = []
    for subs in by_student.values():
        graded = pick_graded_submission(assignment, subs)
        if graded.max_score:
            percents.append(min(100.0, 100.0 * compute_effective_score(graded) / graded.max_score))
    buckets = [0] * 10
    for pct in percents:
        buckets[min(9, int(pct // 10))] += 1

    return AssignmentAnalyticsOut(
        assignment_id=assignment.id,
        assignment_title=assignment.title,
        total_submissions=len(submissions),
        enrolled_count=db.query(Enrollment).filter(Enrollment.course_id == assignment.course_id).count(),
        submitted_count=len(by_student),
        average_score_pct=round(mean(percents), 1) if percents else None,
        median_score_pct=round(median(percents), 1) if percents else None,
        score_buckets=buckets,
        status_counts=dict(status_counts),
        hardest_test_case_name=hardest.name if hardest else None,
        hardest_test_pass_rate_pct=hardest.pass_rate_pct if hardest else None,
        test_stats=stats,
    )
