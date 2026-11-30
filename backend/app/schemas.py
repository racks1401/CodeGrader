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


class AssignmentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=1)
    allowed_languages: list[str] = Field(default_factory=lambda: ["python"])
    time_limit_ms: int = Field(default=2000, ge=100, le=30000)
    max_score: float = Field(default=100.0, gt=0.0)
    due_at: datetime | None = None
    is_published: bool = True
    test_cases: list[TestCaseCreate] = Field(default_factory=list)


class AssignmentUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    allowed_languages: list[str] | None = None
    time_limit_ms: int | None = Field(default=None, ge=100, le=30000)
    max_score: float | None = Field(default=None, gt=0.0)
    due_at: datetime | None = None
    is_published: bool | None = None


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
    test_cases: list[TestCaseOut] = Field(default_factory=list)


class SubmissionCreate(BaseModel):
    language: str = "python"
    source_code: str = Field(min_length=1)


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
    compile_error_excerpt: str = ""
    submitted_at: datetime
    results: list[SubmissionResultOut] = Field(default_factory=list)


class GradebookEntryOut(BaseModel):
    student_id: int
    student_name: str
    student_email: str
    assignment_id: int
    assignment_title: str
    submission_count: int
    best_score: float
    latest_score: float
    max_score: float
    latest_status: str | None
    latest_submitted_at: datetime | None
