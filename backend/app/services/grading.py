from datetime import datetime, timezone
from pathlib import Path
import tempfile

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Assignment, Submission, SubmissionResult, TestCase, User
from app.runner.registry import canonical_language, get_runner
from app.services.comparators import compare_outputs, normalize_whitespace
from app.services.late_penalty import compute_effective_score, compute_late_penalty
from app.schemas import (
    DryRunOut,
    SubmissionCommentOut,
    SubmissionOut,
    SubmissionResultOut,
    TestCaseOut,
)


def normalize_output(text: str) -> str:
    return normalize_whitespace(text)


def _execute_against_cases(
    assignment: Assignment,
    language: str,
    source_code: str,
    test_cases: list[TestCase],
) -> tuple[str, str, list[dict], float, float]:
    canon_lang = canonical_language(language)
    runner = get_runner(canon_lang)
    total_possible = sum(tc.points for tc in test_cases) if test_cases else assignment.max_score

    temp_dir = tempfile.TemporaryDirectory(prefix="codegrader_")
    try:
        workdir = Path(temp_dir.name)
        compiled = runner.prepare(workdir, source_code, settings.compile_timeout_ms)
        if not compiled.success:
            return "compile_error", compiled.error_excerpt, [], 0.0, total_possible

        rows: list[dict] = []
        total_awarded = 0.0
        pass_count = 0
        timeout_count = 0
        runtime_err_count = 0

        for tc in test_cases:
            run_res = runner.run_case(
                workdir=workdir,
                compile_result=compiled,
                stdin_text=tc.stdin_text,
                time_limit_ms=assignment.time_limit_ms,
            )
            if run_res.status == "timeout":
                tc_status = "timeout"
                awarded = 0.0
                timeout_count += 1
            elif run_res.status == "runtime_error":
                tc_status = "runtime_error"
                awarded = 0.0
                runtime_err_count += 1
            else:
                matched = compare_outputs(
                    actual=run_res.stdout,
                    expected=tc.expected_stdout,
                    comparator_type=assignment.comparator_type,
                    float_epsilon=assignment.float_epsilon,
                )
                if matched:
                    tc_status = "pass"
                    awarded = tc.points
                    pass_count += 1
                else:
                    tc_status = "fail"
                    awarded = 0.0

            total_awarded += awarded
            rows.append(
                {
                    "test_case": tc,
                    "status": tc_status,
                    "actual_stdout": run_res.stdout,
                    "stderr_excerpt": run_res.stderr,
                    "duration_ms": run_res.duration_ms,
                    "points_awarded": awarded,
                    "output_truncated": run_res.output_truncated,
                    "peak_memory_kb": run_res.peak_memory_kb,
                }
            )

        total_cases = len(test_cases)
        if total_cases > 0 and pass_count == total_cases:
            overall_status = "passed"
        elif pass_count > 0:
            overall_status = "partial"
        elif timeout_count == total_cases and total_cases > 0:
            overall_status = "timeout"
        elif runtime_err_count > 0 and pass_count == 0:
            overall_status = "runtime_error"
        else:
            overall_status = "failed"

        return overall_status, "", rows, round(total_awarded, 2), round(total_possible, 2)
    finally:
        try:
            temp_dir.cleanup()
        except Exception:
            pass


def evaluate_submission(
    db: Session,
    assignment: Assignment,
    student: User,
    language: str,
    source_code: str,
    submitted_at: datetime | None = None,
) -> Submission:
    sub_time = submitted_at or datetime.now(timezone.utc)
    canon_lang = canonical_language(language)
    test_cases = (
        db.query(TestCase)
        .filter(TestCase.assignment_id == assignment.id)
        .order_by(TestCase.order_index, TestCase.id)
        .all()
    )

    overall_status, compile_err, rows, raw_score, total_possible = _execute_against_cases(
        assignment=assignment,
        language=canon_lang,
        source_code=source_code,
        test_cases=test_cases,
    )

    late_res = compute_late_penalty(
        due_at=assignment.due_at,
        grace_minutes=assignment.grace_minutes,
        late_penalty_per_day_pct=assignment.late_penalty_per_day_pct,
        hard_cutoff_at=assignment.hard_cutoff_at,
        submitted_at=sub_time,
        raw_score=raw_score,
    )

    submission = Submission(
        assignment_id=assignment.id,
        student_id=student.id,
        language=canon_lang,
        source_code=source_code,
        status=overall_status,
        raw_score=raw_score,
        late_penalty_pct=late_res.penalty_pct,
        final_score=late_res.final_score,
        total_score=late_res.final_score,
        max_score=total_possible,
        is_late=late_res.is_late,
        late_days=late_res.late_days,
        compile_error_excerpt=compile_err,
        submitted_at=sub_time,
    )
    db.add(submission)
    db.flush()

    for row in rows:
        tc: TestCase = row["test_case"]
        db.add(
            SubmissionResult(
                submission_id=submission.id,
                test_case_id=tc.id,
                status=row["status"],
                actual_stdout=row["actual_stdout"],
                stderr_excerpt=row["stderr_excerpt"],
                duration_ms=row["duration_ms"],
                points_awarded=row["points_awarded"],
                output_truncated=row["output_truncated"],
                peak_memory_kb=row["peak_memory_kb"],
            )
        )

    db.commit()
    db.refresh(submission)
    return submission


def reevaluate_existing_submission(db: Session, assignment: Assignment, submission: Submission) -> None:
    test_cases = (
        db.query(TestCase)
        .filter(TestCase.assignment_id == assignment.id)
        .order_by(TestCase.order_index, TestCase.id)
        .all()
    )
    overall_status, compile_err, rows, raw_score, total_possible = _execute_against_cases(
        assignment=assignment,
        language=submission.language,
        source_code=submission.source_code,
        test_cases=test_cases,
    )

    # Recompute penalty against original submitted_at (bypassing cutoff since already submitted)
    late_res = compute_late_penalty(
        due_at=assignment.due_at,
        grace_minutes=assignment.grace_minutes,
        late_penalty_per_day_pct=assignment.late_penalty_per_day_pct,
        hard_cutoff_at=None,
        submitted_at=submission.submitted_at,
        raw_score=raw_score,
    )

    db.query(SubmissionResult).filter(SubmissionResult.submission_id == submission.id).delete()
    for row in rows:
        tc: TestCase = row["test_case"]
        db.add(
            SubmissionResult(
                submission_id=submission.id,
                test_case_id=tc.id,
                status=row["status"],
                actual_stdout=row["actual_stdout"],
                stderr_excerpt=row["stderr_excerpt"],
                duration_ms=row["duration_ms"],
                points_awarded=row["points_awarded"],
                output_truncated=row["output_truncated"],
                peak_memory_kb=row["peak_memory_kb"],
            )
        )

    submission.status = overall_status
    submission.compile_error_excerpt = compile_err
    submission.raw_score = raw_score
    submission.late_penalty_pct = late_res.penalty_pct
    submission.final_score = late_res.final_score
    submission.is_late = late_res.is_late
    submission.late_days = late_res.late_days
    submission.max_score = total_possible
    submission.total_score = compute_effective_score(submission)


def run_public_dry_run(
    db: Session,
    assignment: Assignment,
    language: str,
    source_code: str,
) -> DryRunOut:
    canon_lang = canonical_language(language)
    public_cases = (
        db.query(TestCase)
        .filter(TestCase.assignment_id == assignment.id, TestCase.is_hidden.is_(False))
        .order_by(TestCase.order_index, TestCase.id)
        .all()
    )
    overall_status, compile_err, rows, public_score, public_max = _execute_against_cases(
        assignment=assignment,
        language=canon_lang,
        source_code=source_code,
        test_cases=public_cases,
    )
    serialized_results = [
        SubmissionResultOut(
            id=idx + 1,
            test_case_id=row["test_case"].id,
            test_case_name=row["test_case"].name,
            is_hidden=False,
            status=row["status"],
            stdin_text=row["test_case"].stdin_text,
            expected_stdout=row["test_case"].expected_stdout,
            actual_stdout=row["actual_stdout"],
            stderr_excerpt=row["stderr_excerpt"],
            duration_ms=row["duration_ms"],
            points_awarded=row["points_awarded"],
            max_points=row["test_case"].points,
            output_truncated=row["output_truncated"],
            peak_memory_kb=row["peak_memory_kb"],
        )
        for idx, row in enumerate(rows)
    ]
    return DryRunOut(
        assignment_id=assignment.id,
        language=canon_lang,
        status=overall_status,
        compile_error_excerpt=compile_err,
        public_score=public_score,
        public_max_score=public_max,
        results=serialized_results,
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
    result_items: list[SubmissionResultOut] = []
    for res in submission.results:
        tc = res.test_case
        hide = tc.is_hidden and not is_instructor
        result_items.append(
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

    comments_out = [
        SubmissionCommentOut(
            id=c.id,
            submission_id=c.submission_id,
            author_id=c.author_id,
            author_name=c.author.name if c.author else "Instructor",
            line_number=c.line_number,
            comment_text=c.comment_text,
            created_at=c.created_at,
        )
        for c in submission.comments
    ]

    effective_total = compute_effective_score(submission)
    return SubmissionOut(
        id=submission.id,
        assignment_id=submission.assignment_id,
        student_id=submission.student_id,
        student_name=submission.student.name if submission.student else None,
        student_email=submission.student.email if submission.student else None,
        language=submission.language,
        source_code=submission.source_code,
        status=submission.status,
        total_score=effective_total,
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
        results=result_items,
        comments=comments_out,
    )
