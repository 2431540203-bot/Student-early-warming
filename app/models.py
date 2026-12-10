"""Schema dữ liệu.

Thiết kế theo hướng "data warehouse nhỏ": bảng thô (enrollment, weekly_activity)
+ bảng dẫn xuất (risk_scores) + bảng nghiệp vụ (interventions, audit_logs).

Điểm quan trọng: risk_scores lưu KÈM cutoff_week và drivers_json, nên mỗi lần
chấm điểm là một ảnh chụp (snapshot) tái lập được — đây là thứ giám khảo hay hỏi.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="advisor")  # admin|advisor|faculty
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)

    students: Mapped[list["Student"]] = relationship(back_populates="advisor")
    courses: Mapped[list["Course"]] = relationship(back_populates="lecturer")


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), index=True)
    cohort: Mapped[str] = mapped_column(String(20))          # K20, K21...
    major: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160))
    entry_year: Mapped[int] = mapped_column(Integer)
    advisor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)

    # dữ liệu nền từ học kỳ trước (có sẵn trước cutoff -> không leakage)
    prev_gpa: Mapped[float] = mapped_column(Float, default=2.5)
    prev_failed_credits: Mapped[int] = mapped_column(Integer, default=0)
    scholarship: Mapped[bool] = mapped_column(Boolean, default=False)
    tuition_arrears: Mapped[float] = mapped_column(Float, default=0.0)

    # nhãn kết quả cuối kỳ (chỉ dùng để train/eval, KHÔNG hiển thị cho cố vấn)
    dropped_out: Mapped[bool] = mapped_column(Boolean, default=False)

    advisor: Mapped[User | None] = relationship(back_populates="students")
    enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="student")


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(160))
    credits: Mapped[int] = mapped_column(Integer, default=3)
    term_code: Mapped[str] = mapped_column(String(20), index=True)
    lecturer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    lecturer: Mapped[User | None] = relationship(back_populates="courses")


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("student_id", "course_id", name="uq_enroll"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True)
    midterm_score: Mapped[float | None] = mapped_column(Float)   # thang 10
    attendance_rate: Mapped[float] = mapped_column(Float, default=1.0)  # 0..1

    student: Mapped[Student] = relationship(back_populates="enrollments")
    course: Mapped[Course] = relationship()


class WeeklyActivity(Base):
    """Tương tác LMS gộp theo tuần — tương đương bảng aggregate từ Moodle logs."""

    __tablename__ = "weekly_activity"
    __table_args__ = (
        UniqueConstraint("student_id", "term_code", "week", name="uq_week"),
        Index("ix_week_term", "term_code", "week"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    term_code: Mapped[str] = mapped_column(String(20))
    week: Mapped[int] = mapped_column(Integer)
    logins: Mapped[int] = mapped_column(Integer, default=0)
    active_minutes: Mapped[int] = mapped_column(Integer, default=0)
    resources_viewed: Mapped[int] = mapped_column(Integer, default=0)
    submissions_due: Mapped[int] = mapped_column(Integer, default=0)
    submissions_on_time: Mapped[int] = mapped_column(Integer, default=0)
    video_completion: Mapped[float] = mapped_column(Float, default=0.0)
    forum_posts: Mapped[int] = mapped_column(Integer, default=0)


class RiskScore(Base):
    __tablename__ = "risk_scores"
    __table_args__ = (
        UniqueConstraint("student_id", "term_code", "cutoff_week", "model_version", name="uq_score"),
        Index("ix_score_term_week", "term_code", "cutoff_week"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    term_code: Mapped[str] = mapped_column(String(20))
    cutoff_week: Mapped[int] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(Float)
    band: Mapped[str] = mapped_column(String(10))
    model_version: Mapped[str] = mapped_column(String(30), default="v1")
    drivers_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)

    student: Mapped[Student] = relationship()


class Intervention(Base):
    __tablename__ = "interventions"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    risk_score_id: Mapped[int | None] = mapped_column(ForeignKey("risk_scores.id"))
    kind: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    closed_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    outcome_note: Mapped[str] = mapped_column(Text, default="")

    student: Mapped[Student] = relationship()
    author: Mapped[User] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(60), index=True)
    target_type: Mapped[str] = mapped_column(String(40), default="")
    target_id: Mapped[str] = mapped_column(String(40), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, index=True)

    user: Mapped[User | None] = relationship()


class Explanation(Base):
    """Cache lời giải thích (LLM hoặc template) để không gọi lại nhiều lần."""

    __tablename__ = "explanations"

    id: Mapped[int] = mapped_column(primary_key=True)
    risk_score_id: Mapped[int] = mapped_column(ForeignKey("risk_scores.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="template")  # template|llm
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
