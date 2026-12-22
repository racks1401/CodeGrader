from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import tempfile

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Assignment, Submission, SubmissionResult, TestCase, User, utcnow
from app.runner.registry import canonical_language, get_runner
from app.schemas import (
    CustomRunOut,
    DryRunOut,
    SubmissionCommentOut,
    SubmissionOut,
    SubmissionResultOut,
    TestCaseOut,
)
from app.services.comparators import compare_outputs, normalize_whitespace
from app.services.late_penalty import compute_effective_score, compute_late_penalty, ensure_before_cutoff
from app.services.run_queue import run_slot


class NoTestCasesError(Exception):
    pass


@dataclass(frozen=True)
class CaseSpec:
    id: int
    name: str
    stdin_text: str
    expected_stdout: str
    is_hidden: bool
    points: float


@dataclass(frozen=True)
class GradingSpec:
    """Everything a run needs, copied out so no database connection is held while code runs."""

    time_limit_ms: int
    comparator_type: str
    float_epsilon: float
    cases: tuple[CaseSpec, ...]


@dataclass(frozen=True)
class CaseOutcome:
    case: CaseSpec
    status: str
    stdout: str
    stderr: str
    duration_ms: int
    points: float
    output_truncated: bool
    peak_memory_kb: int


@dataclass
class GradeOutcome:
    status: str
    max_score: float
    compile_error: str = ""
    raw_score: float = 0.0
    cases: list[CaseOutcome] = field(default_factory=list)


def normalize_output(text: str) -> str:
    return normalize_whitespace(text)


def build_grading_spec(assignment: Assignment, public_only: bool = False) -> GradingSpec:
    cases = sorted(assignment.test_cases, key=lambda tc: (tc.order_index, tc.id))
    return GradingSpec(
        time_limit_ms=assignment.time_limit_ms,
        comparator_type=assignment.comparator_type,
        float_epsilon=assignment.float_epsilon,
        cases=tuple(
            CaseSpec(tc.id, tc.name, tc.stdin_text, tc.expected_stdout, tc.is_hidden, tc.points)
            for tc in cases
            if not (public_only and tc.is_hidden)
        ),
    )


def grade_source(
    spec: GradingSpec, language: str, source_code: str, reject_when_full: bool = True
) -> GradeOutcome:
    runner = get_runner(language)
    possible = round(sum(case.points for case in spec.cases), 2)
    with run_slot(reject_when_full), _workdir() as tmp:
        workdir = Path(tmp)
        compiled = runner.prepare(workdir, source_code, settings.compile_timeout_ms)
        if not compiled.success:
            return GradeOutcome("compile_error", possible, compile_error=compiled.error_excerpt)
        outcomes = [_grade_case(runner, workdir, compiled, spec, case) for case in spec.cases]

    return GradeOutcome(
        status=_overall_status([o.status for o in outcomes]),
        max_score=possible,
        raw_score=round(sum(o.points for o in outcomes), 2),
        cases=outcomes,
    )


def _workdir() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="codegrader_", ignore_cleanup_errors=True)


def _grade_case(runner, workdir: Path, compiled, spec: GradingSpec, case: CaseSpec) -> CaseOutcome:
    output_cap = max(settings.max_output_bytes, 2 * len(case.expected_stdout.encode("utf-8")))
    run = runner.run_case(
        workdir=workdir,
        compile_result=compiled,
        stdin_text=case.stdin_text,
        time_limit_ms=spec.time_limit_ms,
        max_output_bytes=output_cap,
    )
    status = run.status
    if status == "ok":
        matched = not run.stdout_truncated and compare_outputs(
            run.stdout, case.expected_stdout, spec.comparator_type, spec.float_epsilon
        )
        status = "pass" if matched else "fail"
    return CaseOutcome(
        case=case,
        status=status,
        stdout=run.stdout,
        stderr=run.stderr,
        duration_ms=run.duration_ms,
        points=case.points if status == "pass" else 0.0,
        output_truncated=run.output_truncated,
        peak_memory_kb=run.peak_memory_kb,
    )


def _overall_status(statuses: list[str]) -> str:
    passed = statuses.count("pass")
    if statuses and passed == len(statuses):
        return "passed"
    if passed:
        return "partial"
    if statuses and statuses.count("timeout") == len(statuses):
        return "timeout"
    if "runtime_error" in statuses:
        return "runtime_error"
    return "failed"


def evaluate_submission(
    db: Session,
    assignment: Assignment,
    student: User,
    language: str,
    source_code: str,
    submitted_at: datetime | None = None,
) -> Submission:
    sub_time = submitted_at or datetime.now(timezone.utc)
    language = canonical_language(language)
    ensure_before_cutoff(assignment.hard_cutoff_at, sub_time)
    spec = build_grading_spec(assignment)
    if not spec.cases:
        raise NoTestCasesError("This assignment has no test cases yet")

    db.commit()
    graded_at = utcnow()
    outcome = grade_source(spec, language, source_code)

    submission = Submission(
        assignment_id=assignment.id,
        student_id=student.id,
        language=language,
        source_code=source_code,
        submitted_at=sub_time,
        manual_adjustment_points=0.0,
    )
    apply_outcome(db, assignment, submission, outcome, graded_at)
    db.commit()
    db.refresh(submission)
    return submission


def apply_outcome(
    db: Session, assignment: Assignment, submission: Submission, outcome: GradeOutcome, graded_at: datetime
) -> None:
    late = compute_late_penalty(
        due_at=assignment.due_at,
        grace_minutes=assignment.grace_minutes,
        late_penalty_per_day_pct=assignment.late_penalty_per_day_pct,
        hard_cutoff_at=None,
        submitted_at=submission.submitted_at,
        raw_score=outcome.raw_score,
    )
    submission.status = outcome.status
    submission.compile_error_excerpt = outcome.compile_error
    submission.raw_score = outcome.raw_score
    submission.max_score = outcome.max_score
    submission.late_penalty_pct = late.penalty_pct
    submission.final_score = late.final_score
    submission.is_late = late.is_late
    submission.late_days = late.late_days
    submission.graded_at = graded_at
    submission.total_score = compute_effective_score(submission)

    existing_ids = {
        row.id for row in db.query(TestCase.id).filter(TestCase.assignment_id == submission.assignment_id)
    }
    submission.results = [
        SubmissionResult(
            test_case_id=item.case.id,
            status=item.status,
            actual_stdout=item.stdout,
            stderr_excerpt=item.stderr,
            duration_ms=item.duration_ms,
            points_awarded=item.points,
            output_truncated=item.output_truncated,
            peak_memory_kb=item.peak_memory_kb,
        )
        for item in outcome.cases
        if item.case.id in existing_ids
    ]
    db.add(submission)


def run_sample_tests(
    db: Session, assignment: Assignment, language: str, source_code: str, include_hidden: bool = False
) -> DryRunOut:
    assignment_id = assignment.id
    spec = build_grading_spec(assignment, public_only=not include_hidden)
    if not spec.cases:
        raise NoTestCasesError("There are no public tests to run, try custom input instead")
    db.commit()
    outcome = grade_source(spec, language, source_code)
    return DryRunOut(
        assignment_id=assignment_id,
        language=canonical_language(language),
        status=outcome.status,
        compile_error_excerpt=outcome.compile_error,
        public_score=outcome.raw_score,
        public_max_score=outcome.max_score,
        results=[
            SubmissionResultOut(
                id=idx,
                test_case_id=item.case.id,
                test_case_name=item.case.name,
                is_hidden=item.case.is_hidden,
                status=item.status,
                stdin_text=item.case.stdin_text,
                expected_stdout=item.case.expected_stdout,
                actual_stdout=item.stdout,
                stderr_excerpt=item.stderr,
                duration_ms=item.duration_ms,
                points_awarded=item.points,
                max_points=item.case.points,
                output_truncated=item.output_truncated,
                peak_memory_kb=item.peak_memory_kb,
            )
            for idx, item in enumerate(outcome.cases, start=1)
        ],
    )


def run_custom_input(
    db: Session, assignment: Assignment, language: str, source_code: str, stdin_text: str
) -> CustomRunOut:
    time_limit_ms = assignment.time_limit_ms
    db.commit()
    runner = get_runner(language)
    with run_slot(), _workdir() as tmp:
        workdir = Path(tmp)
        compiled = runner.prepare(workdir, source_code, settings.compile_timeout_ms)
        if not compiled.success:
            return CustomRunOut(status="compile_error", compile_error_excerpt=compiled.error_excerpt)
        run = runner.run_case(workdir, compiled, stdin_text, time_limit_ms)
    return CustomRunOut(
        status=run.status,
        stdout=run.stdout,
        stderr=run.stderr,
        duration_ms=run.duration_ms,
        peak_memory_kb=run.peak_memory_kb,
        output_truncated=run.output_truncated,
    )


def serialize_test_case(tc: TestCase, is_instructor: bool) -> TestCaseOut:
    hide = tc.is_hidden and not is_instructor
    return TestCaseOut(
        id=tc.id,
        assignment_id=tc.assignment_id,
        name=tc.name,
        stdin_text=None if hide else tc.stdin_text,
        expected_stdout=None if hide else tc.expected_stdout,
        is_hidden=tc.is_hidden,
        points=tc.points,
        order_index=tc.order_index,
    )


def serialize_submission(submission: Submission, is_instructor: bool) -> SubmissionOut:
    results: list[SubmissionResultOut] = []
    for res in submission.results:
        tc = res.test_case
        hide = tc.is_hidden and not is_instructor
        results.append(
            SubmissionResultOut(
                id=res.id,
                test_case_id=res.test_case_id,
                test_case_name=tc.name,
                is_hidden=tc.is_hidden,
                status=res.status,
                stdin_text=None if hide else tc.stdin_text,
                expected_stdout=None if hide else tc.expected_stdout,
                actual_stdout=None if hide else res.actual_stdout,
                stderr_excerpt="" if hide else res.stderr_excerpt,
                duration_ms=res.duration_ms,
                points_awarded=res.points_awarded,
                max_points=tc.points,
                output_truncated=res.output_truncated,
                peak_memory_kb=res.peak_memory_kb,
            )
        )

    return SubmissionOut(
        id=submission.id,
        assignment_id=submission.assignment_id,
        student_id=submission.student_id,
        student_name=submission.student.name,
        student_email=submission.student.email,
        language=submission.language,
        source_code=submission.source_code,
        status=submission.status,
        total_score=compute_effective_score(submission),
        max_score=submission.max_score,
        raw_score=submission.raw_score,
        late_penalty_pct=submission.late_penalty_pct,
        final_score=submission.final_score,
        is_late=submission.is_late,
        late_days=submission.late_days,
        manual_adjustment_points=submission.manual_adjustment_points,
        override_score=submission.override_score,
        override_reason=submission.override_reason,
        compile_error_excerpt=submission.compile_error_excerpt,
        submitted_at=submission.submitted_at,
        results=results,
        comments=[
            SubmissionCommentOut(
                id=c.id,
                submission_id=c.submission_id,
                author_id=c.author_id,
                author_name=c.author.name,
                line_number=c.line_number,
                comment_text=c.comment_text,
                created_at=c.created_at,
            )
            for c in submission.comments
        ],
    )
