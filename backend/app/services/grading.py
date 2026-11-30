from sqlalchemy.orm import Session

from app.models import Assignment, Submission, SubmissionResult, TestCase, User
from app.runner.python_runner import run_python_code
from app.schemas import SubmissionOut, SubmissionResultOut, TestCaseOut


def normalize_output(text: str) -> str:
    """Normalize CRLF/CR to LF and strip trailing whitespace on each line and overall."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    stripped_lines = [line.rstrip() for line in lines]
    return "\n".join(stripped_lines).strip()


def evaluate_submission(
    db: Session,
    assignment: Assignment,
    student: User,
    language: str,
    source_code: str,
) -> Submission:
    test_cases = (
        db.query(TestCase)
        .filter(TestCase.assignment_id == assignment.id)
        .order_by(TestCase.order_index, TestCase.id)
        .all()
    )
    total_possible = sum(tc.points for tc in test_cases) if test_cases else assignment.max_score

    submission = Submission(
        assignment_id=assignment.id,
        student_id=student.id,
        language=language,
        source_code=source_code,
        status="failed",
        total_score=0.0,
        max_score=total_possible,
    )
    db.add(submission)
    db.flush()

    total_awarded = 0.0
    pass_count = 0
    timeout_count = 0
    runtime_err_count = 0

    for tc in test_cases:
        run_res = run_python_code(
            source_code=source_code,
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
            if normalize_output(run_res.stdout) == normalize_output(tc.expected_stdout):
                tc_status = "pass"
                awarded = tc.points
                pass_count += 1
            else:
                tc_status = "fail"
                awarded = 0.0

        total_awarded += awarded
        db.add(
            SubmissionResult(
                submission_id=submission.id,
                test_case_id=tc.id,
                status=tc_status,
                actual_stdout=run_res.stdout,
                stderr_excerpt=run_res.stderr,
                duration_ms=run_res.duration_ms,
                points_awarded=awarded,
            )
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

    submission.status = overall_status
    submission.total_score = round(total_awarded, 2)
    submission.max_score = round(total_possible, 2)
    db.commit()
    db.refresh(submission)
    return submission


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
            )
        )

    return SubmissionOut(
        id=submission.id,
        assignment_id=submission.assignment_id,
        student_id=submission.student_id,
        student_name=submission.student.name if submission.student else None,
        student_email=submission.student.email if submission.student else None,
        language=submission.language,
        source_code=submission.source_code,
        status=submission.status,
        total_score=submission.total_score,
        max_score=submission.max_score,
        compile_error_excerpt=submission.compile_error_excerpt,
        submitted_at=submission.submitted_at,
        results=result_items,
    )
