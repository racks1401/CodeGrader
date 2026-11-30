from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import ensure_course_access, get_current_user, require_instructor
from app.database import get_db
from app.models import Course, Enrollment, User
from app.schemas import CourseCreate, CourseOut, EnrollRequest, EnrollmentOut

router = APIRouter(prefix="/api/courses", tags=["courses"])


def _serialize_course(course: Course) -> CourseOut:
    return CourseOut(
        id=course.id,
        code=course.code,
        title=course.title,
        instructor_id=course.instructor_id,
        instructor_name=course.instructor.name if course.instructor else None,
        student_count=len(course.enrollments),
        assignment_count=len(course.assignments),
        created_at=course.created_at,
    )


@router.get("", response_model=list[CourseOut])
def list_courses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "instructor":
        courses = (
            db.query(Course)
            .filter(Course.instructor_id == current_user.id)
            .order_by(Course.id)
            .all()
        )
    else:
        courses = (
            db.query(Course)
            .join(Enrollment, Enrollment.course_id == Course.id)
            .filter(Enrollment.student_id == current_user.id)
            .order_by(Course.id)
            .all()
        )
    return [_serialize_course(c) for c in courses]


@router.post("", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    code = payload.code.strip().upper()
    if db.query(Course).filter(Course.code == code).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Course code already exists")
    course = Course(code=code, title=payload.title.strip(), instructor_id=instructor.id)
    db.add(course)
    db.commit()
    db.refresh(course)
    return _serialize_course(course)


@router.get("/{course_id}", response_model=CourseOut)
def get_course(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, current_user)
    return _serialize_course(course)


@router.get("/{course_id}/enrollments", response_model=list[EnrollmentOut])
def list_enrollments(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    ensure_course_access(db, course_id, instructor)
    enrollments = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course_id)
        .order_by(Enrollment.id)
        .all()
    )
    return [
        EnrollmentOut(
            id=e.id,
            course_id=e.course_id,
            student_id=e.student_id,
            student_name=e.student.name,
            student_email=e.student.email,
            created_at=e.created_at,
        )
        for e in enrollments
    ]


@router.post("/{course_id}/enrollments", response_model=EnrollmentOut, status_code=status.HTTP_201_CREATED)
def enroll_student(
    course_id: int,
    payload: EnrollRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    ensure_course_access(db, course_id, instructor)
    email = payload.email.strip().lower()
    student = db.query(User).filter(User.email == email).first()
    if not student or student.role != "student":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student account not found")
    existing = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course_id, Enrollment.student_id == student.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Student already enrolled")
    enrollment = Enrollment(course_id=course_id, student_id=student.id)
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)
    return EnrollmentOut(
        id=enrollment.id,
        course_id=enrollment.course_id,
        student_id=enrollment.student_id,
        student_name=student.name,
        student_email=student.email,
        created_at=enrollment.created_at,
    )


@router.delete("/{course_id}/enrollments/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_enrollment(
    course_id: int,
    student_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    ensure_course_access(db, course_id, instructor)
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course_id, Enrollment.student_id == student_id)
        .first()
    )
    if not enrollment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")
    db.delete(enrollment)
    db.commit()
