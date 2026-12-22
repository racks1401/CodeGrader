import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.auth import ensure_course_access, get_current_user, require_instructor
from app.database import get_db
from app.models import Assignment, Course, Enrollment, User
from app.schemas import (
    BulkEnrollOut,
    BulkEnrollRequest,
    CourseCreate,
    CourseJoin,
    CourseOut,
    CourseUpdate,
    EnrollmentOut,
    EnrollRequest,
)

router = APIRouter(prefix="/api/courses", tags=["courses"])

_JOIN_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def new_join_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(_JOIN_ALPHABET) for _ in range(8))
        if not db.query(Course.id).filter(Course.join_code == code).first():
            return code


def _serialize_courses(db: Session, courses: list[Course], user: User) -> list[CourseOut]:
    ids = [c.id for c in courses]
    is_instructor = user.role == "instructor"

    def counts(model, *conditions) -> dict[int, int]:
        rows = db.query(model.course_id, func.count()).filter(model.course_id.in_(ids), *conditions)
        return dict(rows.group_by(model.course_id).tuples())

    students = counts(Enrollment)
    assignments = counts(Assignment, *([] if is_instructor else [Assignment.is_published.is_(True)]))
    return [
        CourseOut(
            id=c.id,
            code=c.code,
            title=c.title,
            instructor_id=c.instructor_id,
            instructor_name=c.instructor.name,
            student_count=students.get(c.id, 0),
            assignment_count=assignments.get(c.id, 0),
            join_code=c.join_code if is_instructor else None,
            created_at=c.created_at,
        )
        for c in courses
    ]


def _serialize_enrollment(enrollment: Enrollment) -> EnrollmentOut:
    return EnrollmentOut(
        id=enrollment.id,
        course_id=enrollment.course_id,
        student_id=enrollment.student_id,
        student_name=enrollment.student.name,
        student_email=enrollment.student.email,
        created_at=enrollment.created_at,
    )


@router.get("", response_model=list[CourseOut])
def list_courses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Course).options(joinedload(Course.instructor)).order_by(Course.id)
    if current_user.role == "instructor":
        query = query.filter(Course.instructor_id == current_user.id)
    else:
        query = query.join(Enrollment).filter(Enrollment.student_id == current_user.id)
    return _serialize_courses(db, query.all(), current_user)


@router.post("", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = Course(
        code=payload.code, title=payload.title, instructor_id=instructor.id, join_code=new_join_code(db)
    )
    db.add(course)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Course code already exists")
    db.refresh(course)
    return _serialize_courses(db, [course], instructor)[0]


@router.post("/join", response_model=CourseOut)
def join_course(
    payload: CourseJoin,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "student":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only students can join a course")
    course = db.query(Course).filter(Course.join_code == payload.join_code).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No course uses this join code")
    db.add(Enrollment(course_id=course.id, student_id=current_user.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are already in this course")
    return _serialize_courses(db, [course], current_user)[0]


@router.get("/{course_id}", response_model=CourseOut)
def get_course(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, current_user)
    return _serialize_courses(db, [course], current_user)[0]


@router.patch("/{course_id}", response_model=CourseOut)
def update_course(
    course_id: int,
    payload: CourseUpdate,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, instructor)
    course.title = payload.title
    db.commit()
    return _serialize_courses(db, [course], instructor)[0]


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    db.delete(ensure_course_access(db, course_id, instructor))
    db.commit()


@router.post("/{course_id}/join-code", response_model=CourseOut)
def reset_join_code(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = ensure_course_access(db, course_id, instructor)
    course.join_code = new_join_code(db)
    db.commit()
    return _serialize_courses(db, [course], instructor)[0]


@router.get("/{course_id}/enrollments", response_model=list[EnrollmentOut])
def list_enrollments(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    ensure_course_access(db, course_id, instructor)
    enrollments = (
        db.query(Enrollment)
        .options(joinedload(Enrollment.student))
        .filter(Enrollment.course_id == course_id)
        .order_by(Enrollment.id)
    )
    return [_serialize_enrollment(e) for e in enrollments]


@router.post("/{course_id}/enrollments", response_model=EnrollmentOut, status_code=status.HTTP_201_CREATED)
def enroll_student(
    course_id: int,
    payload: EnrollRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    result = enroll_students(course_id, BulkEnrollRequest(emails=[payload.email]), instructor, db)
    if result.not_found:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student account not found")
    if result.already_enrolled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Student already enrolled")
    return result.enrolled[0]


@router.post("/{course_id}/enrollments/bulk", response_model=BulkEnrollOut)
def enroll_students(
    course_id: int,
    payload: BulkEnrollRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    ensure_course_access(db, course_id, instructor)
    emails = list(dict.fromkeys(e.strip().lower() for e in payload.emails if e.strip()))
    students = {
        u.email: u for u in db.query(User).filter(User.email.in_(emails), User.role == "student")
    }
    enrolled_ids = {
        row.student_id for row in db.query(Enrollment.student_id).filter(Enrollment.course_id == course_id)
    }
    added = [
        Enrollment(course_id=course_id, student_id=students[e].id)
        for e in emails
        if e in students and students[e].id not in enrolled_ids
    ]
    db.add_all(added)
    db.commit()
    return BulkEnrollOut(
        enrolled=[_serialize_enrollment(e) for e in added],
        already_enrolled=[e for e in emails if e in students and students[e].id in enrolled_ids],
        not_found=[e for e in emails if e not in students],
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
