from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=4, max_length=128)
    role: Literal["instructor", "student"] = "student"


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


class CourseCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=2, max_length=200)


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    title: str
    instructor_id: int
    instructor_name: str | None = None
    student_count: int = 0
    assignment_count: int = 0
    created_at: datetime


class EnrollRequest(BaseModel):
    email: str


class EnrollmentOut(BaseModel):
    id: int
    course_id: int
    student_id: int
    student_name: str
    student_email: str
    created_at: datetime


class TestCaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    stdin_text: str = ""
    expected_stdout: str = ""
    is_hidden: bool = False
    points: float = Field(default=10.0, ge=0.0)
    order_index: int = Field(default=0, ge=0)


class TestCaseUpdate(BaseModel):
    name: str | None = None
    stdin_text: str | None = None
    expected_stdout: str | None = None
    is_hidden: bool | None = None
    points: float | None = Field(default=None, ge=0.0)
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


ComparatorType = Literal["exact", "whitespace_normalized", "unordered_lines", "float_tolerance"]
GradingPolicyType = Literal["best", "latest"]


class AssignmentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=1)
    allowed_languages: list[str] = Field(default_factory=lambda: ["python"])
    time_limit_ms: int = Field(default=2000, ge=100, le=30000)
    max_score: float = Field(default=100.0, gt=0.0)
    due_at: datetime | None = None
    is_published: bool = True
    comparator_type: ComparatorType = "whitespace_normalized"
    float_epsilon: float = Field(default=1e-6, ge=0.0)
    grace_minutes: int = Field(default=0, ge=0)
    late_penalty_per_day_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    hard_cutoff_at: datetime | None = None
    grading_policy: GradingPolicyType = "best"
    starter_code: dict[str, str] = Field(default_factory=dict)
    test_cases: list[TestCaseCreate] = Field(default_factory=list)


class AssignmentUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    allowed_languages: list[str] | None = None
    time_limit_ms: int | None = Field(default=None, ge=100, le=30000)
    max_score: float | None = Field(default=None, gt=0.0)
    due_at: datetime | None = None
    is_published: bool | None = None
    comparator_type: ComparatorType | None = None
    float_epsilon: float | None = Field(default=None, ge=0.0)
    grace_minutes: int | None = Field(default=None, ge=0)
    late_penalty_per_day_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    hard_cutoff_at: datetime | None = None
    grading_policy: GradingPolicyType | None = None
    starter_code: dict[str, str] | None = None


class AssignmentOut(BaseModel):
    id: int
    course_id: int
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
    test_cases: list[TestCaseOut] = Field(default_factory=list)


class SubmissionCreate(BaseModel):
    language: str = "python"
    source_code: str = Field(min_length=1)


class SubmissionCommentCreate(BaseModel):
    line_number: int = Field(ge=1)
    comment_text: str = Field(min_length=1, max_length=2000)


class SubmissionCommentOut(BaseModel):
    id: int
    submission_id: int
    author_id: int
    author_name: str
    line_number: int
    comment_text: str
    created_at: datetime


class ManualGradeUpdate(BaseModel):
    manual_adjustment_points: float | None = None
    override_score: float | None = Field(default=None, ge=0.0)
    clear_override: bool = False
    override_reason: str = ""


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
    reason: str = Field(default="Manual batch re-grade", min_length=1, max_length=255)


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
