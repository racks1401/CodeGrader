from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.runner.registry import canonical_language, is_supported


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _check_languages(values: list[str]) -> list[str]:
    unknown = [v for v in values if not is_supported(v)]
    if unknown:
        raise ValueError(f"Unsupported language: {', '.join(unknown)}")
    return list(dict.fromkeys(canonical_language(v) for v in values))


def _check_starter_code(value: dict[str, str]) -> dict[str, str]:
    unknown = [k for k in value if not is_supported(k)]
    if unknown:
        raise ValueError(f"Unsupported language: {', '.join(unknown)}")
    return {canonical_language(k): v for k, v in value.items()}


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


Trimmed = BeforeValidator(_strip)
Name = Annotated[str, Trimmed, Field(min_length=1, max_length=120)]
Title = Annotated[str, Trimmed, Field(min_length=2, max_length=200)]
Email = Annotated[
    str, Trimmed, Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"), AfterValidator(str.lower)
]
Password = Annotated[str, Field(min_length=8, max_length=128)]
Languages = Annotated[list[str], Field(min_length=1), AfterValidator(_check_languages)]
StarterCode = Annotated[dict[str, str], AfterValidator(_check_starter_code)]
UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]
Points = Annotated[float, Field(ge=0.0, le=10000.0, allow_inf_nan=False)]
ComparatorType = Literal["exact", "whitespace_normalized", "unordered_lines", "float_tolerance"]
GradingPolicyType = Literal["best", "latest"]


class LoginRequest(BaseModel):
    email: str
    password: str = Field(max_length=128)


class RegisterRequest(BaseModel):
    name: Name
    email: Email
    password: Password
    role: Literal["instructor", "student"] = "student"
    instructor_code: str = ""


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: Password


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class LanguageOut(BaseModel):
    id: str
    label: str
    available: bool


class MetaOut(BaseModel):
    languages: list[LanguageOut]
    demo_accounts: bool
    instructor_code_required: bool


class CourseCreate(BaseModel):
    code: Annotated[str, Trimmed, Field(min_length=2, max_length=40), AfterValidator(str.upper)]
    title: Title


class CourseUpdate(BaseModel):
    title: Title


class CourseJoin(BaseModel):
    join_code: Annotated[str, Trimmed, Field(min_length=4, max_length=12), AfterValidator(str.upper)]


class CourseOut(BaseModel):
    id: int
    code: str
    title: str
    instructor_id: int
    instructor_name: str | None = None
    student_count: int = 0
    assignment_count: int = 0
    join_code: str | None = None
    created_at: datetime


class EnrollRequest(BaseModel):
    email: str


class BulkEnrollRequest(BaseModel):
    emails: list[str] = Field(min_length=1, max_length=500)


class EnrollmentOut(BaseModel):
    id: int
    course_id: int
    student_id: int
    student_name: str
    student_email: str
    created_at: datetime


class BulkEnrollOut(BaseModel):
    enrolled: list[EnrollmentOut]
    already_enrolled: list[str]
    not_found: list[str]


class TestCaseCreate(BaseModel):
    name: Name
    stdin_text: str = ""
    expected_stdout: str = ""
    is_hidden: bool = False
    points: Points = 10.0
    order_index: int | None = Field(default=None, ge=0)


class TestCaseUpdate(BaseModel):
    name: Name | None = None
    stdin_text: str | None = None
    expected_stdout: str | None = None
    is_hidden: bool | None = None
    points: Points | None = None
    order_index: int | None = Field(default=None, ge=0)


class TestCaseOut(BaseModel):
    id: int
    assignment_id: int
    name: str
    stdin_text: str | None = None
    expected_stdout: str | None = None
    is_hidden: bool
    points: float
    order_index: int


class AssignmentCreate(BaseModel):
    title: Title
    description: Annotated[str, Trimmed, Field(min_length=1)]
    allowed_languages: Languages = ["python"]
    time_limit_ms: int = Field(default=2000, ge=100, le=30000)
    max_score: float = Field(default=100.0, gt=0.0, allow_inf_nan=False)
    due_at: UtcDatetime | None = None
    is_published: bool = True
    comparator_type: ComparatorType = "whitespace_normalized"
    float_epsilon: float = Field(default=1e-6, ge=0.0, allow_inf_nan=False)
    grace_minutes: int = Field(default=0, ge=0, le=100000)
    late_penalty_per_day_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    hard_cutoff_at: UtcDatetime | None = None
    grading_policy: GradingPolicyType = "best"
    starter_code: StarterCode = Field(default_factory=dict)
    max_attempts: int | None = Field(default=None, ge=1, le=1000)
    test_cases: list[TestCaseCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def _cutoff_after_due(self):
        check_cutoff(self.due_at, self.hard_cutoff_at)
        return self


class AssignmentUpdate(BaseModel):
    title: Title | None = None
    description: Annotated[str, Trimmed, Field(min_length=1)] | None = None
    allowed_languages: Languages | None = None
    time_limit_ms: int | None = Field(default=None, ge=100, le=30000)
    max_score: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    due_at: UtcDatetime | None = None
    is_published: bool | None = None
    comparator_type: ComparatorType | None = None
    float_epsilon: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    grace_minutes: int | None = Field(default=None, ge=0, le=100000)
    late_penalty_per_day_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    hard_cutoff_at: UtcDatetime | None = None
    grading_policy: GradingPolicyType | None = None
    starter_code: StarterCode | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=1000)


def check_cutoff(due_at: datetime | None, hard_cutoff_at: datetime | None) -> None:
    if due_at and hard_cutoff_at and hard_cutoff_at < due_at:
        raise ValueError("Hard cutoff must be on or after the due date")


class AssignmentOut(BaseModel):
    id: int
    course_id: int
    course_code: str
    course_title: str
    title: str
    description: str
    allowed_languages: list[str]
    time_limit_ms: int
    max_score: float
    due_at: datetime | None
    is_published: bool
    created_at: datetime
    comparator_type: str
    float_epsilon: float
    grace_minutes: int
    late_penalty_per_day_pct: float
    hard_cutoff_at: datetime | None
    grading_policy: str
    starter_code: dict[str, str] = Field(default_factory=dict)
    max_attempts: int | None = None
    stale_submission_count: int = 0
    test_cases: list[TestCaseOut] = Field(default_factory=list)


class SubmissionCreate(BaseModel):
    language: str = "python"
    source_code: str = Field(min_length=1)


class CustomRunRequest(SubmissionCreate):
    stdin_text: str = ""


class CustomRunOut(BaseModel):
    status: str
    compile_error_excerpt: str = ""
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    peak_memory_kb: int = 0
    output_truncated: bool = False


class SubmissionCommentCreate(BaseModel):
    line_number: int = Field(ge=1)
    comment_text: Annotated[str, Trimmed, Field(min_length=1, max_length=2000)]


class SubmissionCommentOut(BaseModel):
    id: int
    submission_id: int
    author_id: int
    author_name: str
    line_number: int
    comment_text: str
    created_at: datetime


class ManualGradeUpdate(BaseModel):
    manual_adjustment_points: float | None = Field(default=None, ge=-10000, le=10000, allow_inf_nan=False)
    override_score: Points | None = None
    clear_override: bool = False
    override_reason: Annotated[str, Trimmed, Field(max_length=2000)] = ""


class TestMarkOut(BaseModel):
    name: str
    status: str
    is_hidden: bool


class SubmissionResultOut(BaseModel):
    id: int
    test_case_id: int
    test_case_name: str
    is_hidden: bool
    status: str
    stdin_text: str | None = None
    expected_stdout: str | None = None
    actual_stdout: str | None = None
    stderr_excerpt: str
    duration_ms: int
    points_awarded: float
    max_points: float
    output_truncated: bool = False
    peak_memory_kb: int = 0


class SubmissionSummaryOut(BaseModel):
    id: int
    assignment_id: int
    student_id: int
    student_name: str
    student_email: str
    language: str
    status: str
    total_score: float
    max_score: float
    late_penalty_pct: float
    is_late: bool
    late_days: int
    has_override: bool
    comment_count: int
    submitted_at: datetime
    marks: list[TestMarkOut] = Field(default_factory=list)


class SubmissionOut(BaseModel):
    id: int
    assignment_id: int
    student_id: int
    student_name: str | None = None
    student_email: str | None = None
    language: str
    source_code: str
    status: str
    total_score: float
    max_score: float
    raw_score: float
    late_penalty_pct: float
    final_score: float
    is_late: bool
    late_days: int
    manual_adjustment_points: float
    override_score: float | None = None
    override_reason: str = ""
    compile_error_excerpt: str = ""
    submitted_at: datetime
    results: list[SubmissionResultOut] = Field(default_factory=list)
    comments: list[SubmissionCommentOut] = Field(default_factory=list)


class DryRunOut(BaseModel):
    assignment_id: int
    language: str
    status: str
    compile_error_excerpt: str = ""
    public_score: float
    public_max_score: float
    results: list[SubmissionResultOut] = Field(default_factory=list)


class RegradeRequest(BaseModel):
    reason: Annotated[str, Trimmed, Field(min_length=1, max_length=255)] = "Manual batch re-grade"


class RegradeDiffOut(BaseModel):
    id: int
    submission_id: int
    student_id: int
    student_name: str
    student_email: str
    old_status: str
    new_status: str
    old_raw_score: float
    new_raw_score: float
    old_final_score: float
    new_final_score: float


class RegradeRunOut(BaseModel):
    id: int
    assignment_id: int
    triggered_by_id: int
    triggered_by_name: str
    reason: str
    total_submissions: int
    changed_count: int
    created_at: datetime
    diffs: list[RegradeDiffOut] = Field(default_factory=list)


class SimilarityPairOut(BaseModel):
    submission_a_id: int
    student_a_id: int
    student_a_name: str
    student_a_email: str
    submission_b_id: int
    student_b_id: int
    student_b_name: str
    student_b_email: str
    language_a: str
    language_b: str
    similarity_score: float
    shared_shingles: int


class ComparedSubmissionOut(BaseModel):
    submission_id: int
    student_name: str
    student_email: str
    submitted_at: datetime
    source_code: str
    matching_lines: list[int]


class SimilarityComparisonOut(BaseModel):
    language: str
    similarity_score: float
    a: ComparedSubmissionOut
    b: ComparedSubmissionOut


class TestCaseStatOut(BaseModel):
    test_case_id: int
    name: str
    is_hidden: bool
    points: float
    total_runs: int
    pass_count: int
    fail_count: int
    timeout_count: int
    runtime_error_count: int
    pass_rate_pct: float
    avg_duration_ms: float


class AssignmentAnalyticsOut(BaseModel):
    assignment_id: int
    assignment_title: str
    total_submissions: int
    enrolled_count: int = 0
    submitted_count: int = 0
    average_score_pct: float | None = None
    median_score_pct: float | None = None
    score_buckets: list[int] = Field(default_factory=lambda: [0] * 10)
    status_counts: dict[str, int] = Field(default_factory=dict)
    hardest_test_case_name: str | None = None
    hardest_test_pass_rate_pct: float | None = None
    test_stats: list[TestCaseStatOut] = Field(default_factory=list)


class GradebookEntryOut(BaseModel):
    student_id: int
    student_name: str
    student_email: str
    assignment_id: int
    assignment_title: str
    grading_policy: str
    submission_id: int | None = None
    submission_count: int
    raw_score: float
    late_penalty_pct: float
    final_score: float
    manual_adjustment_points: float
    effective_score: float
    best_score: float
    latest_score: float
    max_score: float
    latest_status: str | None
    latest_submitted_at: datetime | None
    marks: list[TestMarkOut] = Field(default_factory=list)
