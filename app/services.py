"""Truy vấn nghiệp vụ + phân quyền theo phạm vi dữ liệu.

Mọi truy vấn danh sách sinh viên PHẢI đi qua visible_condition() — không dựa vào
việc ẩn menu trên UI. Đây là guardrail quan trọng nhất của sản phẩm.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.config import BAND_LABEL, CURRENT_TERM, MODEL_VERSION, RISK_HIGH, RISK_MEDIUM
from app.models import Course, Enrollment, Intervention, RiskScore, Student, User

CUTOFFS = [4, 8, 12]


def visible_condition(user: User):
    """Điều kiện SQL giới hạn sinh viên mà user được phép thấy."""
    if user.role == "admin":
        return None
    if user.role == "advisor":
        return Student.advisor_id == user.id
    # faculty: chỉ sinh viên học môn mình dạy
    return Student.id.in_(
        select(Enrollment.student_id)
        .join(Course, Course.id == Enrollment.course_id)
        .where(Course.lecturer_id == user.id)
    )


def scoped(select_stmt: Select, user: User) -> Select:
    cond = visible_condition(user)
    return select_stmt if cond is None else select_stmt.where(cond)


# --------------------------------------------------------------------- cutoffs
def latest_cutoff(db: Session) -> int:
    v = db.scalar(select(func.max(RiskScore.cutoff_week)).where(
        RiskScore.term_code == CURRENT_TERM, RiskScore.model_version == MODEL_VERSION))
    return int(v or 8)


def has_scores(db: Session) -> bool:
    return db.scalar(select(func.count(RiskScore.id)).where(RiskScore.term_code == CURRENT_TERM)) > 0


# ------------------------------------------------------------------- dashboard
@dataclass
class DashboardData:
    total_students: int
    by_band: dict[str, int]
    open_interventions: int
    done_interventions: int
    trend: list[dict]
    top_students: list[dict]
    cutoff: int


def dashboard(db: Session, user: User, cutoff: int) -> DashboardData:
    total = db.scalar(scoped(select(func.count(Student.id)), user)) or 0

    rows = db.execute(
        scoped(
            select(RiskScore.band, func.count(RiskScore.id))
            .join(Student, Student.id == RiskScore.student_id)
            .where(RiskScore.term_code == CURRENT_TERM, RiskScore.cutoff_week == cutoff,
                   RiskScore.model_version == MODEL_VERSION)
            .group_by(RiskScore.band),
            user,
        )
    ).all()
    by_band = {"high": 0, "medium": 0, "low": 0}
    for band, n in rows:
        by_band[band] = int(n)

    ints = db.execute(
        scoped(
            select(Intervention.status, func.count(Intervention.id))
            .join(Student, Student.id == Intervention.student_id)
            .group_by(Intervention.status),
            user,
        )
    ).all()
    int_map = {s: int(n) for s, n in ints}

    trend: list[dict] = []
    for c in CUTOFFS:
        n_high = db.scalar(
            scoped(
                select(func.count(RiskScore.id))
                .join(Student, Student.id == RiskScore.student_id)
                .where(RiskScore.term_code == CURRENT_TERM, RiskScore.cutoff_week == c,
                       RiskScore.band == "high", RiskScore.model_version == MODEL_VERSION),
                user,
            )
        ) or 0
        trend.append({"cutoff": c, "high": int(n_high)})

    top = worklist_items(db, user, cutoff=cutoff, limit=8)

    return DashboardData(
        total_students=int(total),
        by_band=by_band,
        open_interventions=int_map.get("proposed", 0) + int_map.get("in_progress", 0),
        done_interventions=int_map.get("done", 0),
        trend=trend,
        top_students=top,
        cutoff=cutoff,
    )


# -------------------------------------------------------------------- worklist
@dataclass
class WorklistRow:
    student: Student
    score: RiskScore
    drivers: list[dict]
    open_interventions: int
    total_interventions: int = 0


def parse_drivers(raw: str | None) -> tuple[list[dict], list[dict]]:
    """drivers_json lưu dạng {"risk": [...], "protect": [...]} (hỗ trợ cả list cũ)."""
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return [], []
    if isinstance(data, list):
        return data, []
    if isinstance(data, dict):
        return data.get("risk", []) or [], data.get("protect", []) or []
    return [], []


def worklist_items(
    db: Session, user: User, *, cutoff: int, band: str | None = None, q: str | None = None,
    major: str | None = None, limit: int = 25, offset: int = 0,
) -> list[WorklistRow]:
    stmt = (
        select(Student, RiskScore)
        .join(RiskScore, RiskScore.student_id == Student.id)
        .where(RiskScore.term_code == CURRENT_TERM, RiskScore.cutoff_week == cutoff,
               RiskScore.model_version == MODEL_VERSION)
        .order_by(RiskScore.score.desc())
        .limit(limit)
        .offset(offset)
    )
    stmt = scoped(stmt, user)
    if band in {"high", "medium", "low"}:
        stmt = stmt.where(RiskScore.band == band)
    if major:
        stmt = stmt.where(Student.major == major)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Student.full_name.ilike(like), Student.code.ilike(like)))

    rows = db.execute(stmt).all()
    ids = [s.id for s, _ in rows]
    open_counts: dict[int, int] = {}
    total_counts: dict[int, int] = {}
    if ids:
        for sid, status in db.execute(
            select(Intervention.student_id, Intervention.status)
            .where(Intervention.student_id.in_(ids), Intervention.status != "cancelled")
        ).all():
            total_counts[sid] = total_counts.get(sid, 0) + 1
            if status in ("proposed", "in_progress"):
                open_counts[sid] = open_counts.get(sid, 0) + 1

    return [
        WorklistRow(
            student=s, score=r, drivers=parse_drivers(r.drivers_json)[0],
            open_interventions=open_counts.get(s.id, 0),
            total_interventions=total_counts.get(s.id, 0),
        )
        for s, r in rows
    ]


def worklist_count(db: Session, user: User, *, cutoff: int, band: str | None = None, q: str | None = None, major: str | None = None) -> int:
    stmt = (
        select(func.count(RiskScore.id))
        .join(Student, Student.id == RiskScore.student_id)
        .where(RiskScore.term_code == CURRENT_TERM, RiskScore.cutoff_week == cutoff,
               RiskScore.model_version == MODEL_VERSION)
    )
    stmt = scoped(stmt, user)
    if band in {"high", "medium", "low"}:
        stmt = stmt.where(RiskScore.band == band)
    if major:
        stmt = stmt.where(Student.major == major)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Student.full_name.ilike(like), Student.code.ilike(like)))
    return int(db.scalar(stmt) or 0)


def majors(db: Session, user: User) -> list[str]:
    rows = db.execute(scoped(select(Student.major).distinct().order_by(Student.major), user)).scalars().all()
    return [m for m in rows if m]


# --------------------------------------------------------------------- student
def get_student(db: Session, user: User, student_id: int) -> Student | None:
    stmt = scoped(select(Student).where(Student.id == student_id), user)
    return db.scalar(stmt)


def student_scores(db: Session, student_id: int) -> dict[int, RiskScore]:
    rows = db.scalars(
        select(RiskScore).where(RiskScore.student_id == student_id, RiskScore.term_code == CURRENT_TERM,
                                RiskScore.model_version == MODEL_VERSION)
    ).all()
    return {r.cutoff_week: r for r in rows}


def student_enrollments(db: Session, student_id: int) -> list[Enrollment]:
    return list(db.scalars(select(Enrollment).where(Enrollment.student_id == student_id)).all())


def student_activity(db: Session, student_id: int) -> list[dict]:
    from app.models import WeeklyActivity

    rows = db.scalars(
        select(WeeklyActivity).where(WeeklyActivity.student_id == student_id,
                                     WeeklyActivity.term_code == CURRENT_TERM)
        .order_by(WeeklyActivity.week)
    ).all()
    return [
        {"week": r.week, "logins": r.logins, "minutes": r.active_minutes,
         "submitted": r.submissions_on_time, "due": r.submissions_due,
         "video": r.video_completion, "posts": r.forum_posts}
        for r in rows
    ]


def student_interventions(db: Session, student_id: int) -> list[Intervention]:
    return list(db.scalars(
        select(Intervention).where(Intervention.student_id == student_id).order_by(Intervention.created_at.desc())
    ).all())


# ---------------------------------------------------------------- interventions
def interventions_in_scope(db: Session, user: User, status: str | None = None, limit: int = 100) -> list[tuple[Intervention, Student]]:
    stmt = (
        select(Intervention, Student)
        .join(Student, Student.id == Intervention.student_id)
        .order_by(Intervention.created_at.desc())
        .limit(limit)
    )
    stmt = scoped(stmt, user)
    if status in {"proposed", "in_progress", "done", "cancelled"}:
        stmt = stmt.where(Intervention.status == status)
    return [(i, s) for i, s in db.execute(stmt).all()]


# ----------------------------------------------------------------- effectiveness
@dataclass
class Effectiveness:
    cutoff_a: int
    cutoff_b: int
    intervened: dict
    comparison: dict
    by_kind: list[dict]
    caveat: str


def _group_stats(rows: list[tuple[float, float]]) -> dict:
    if not rows:
        return {"n": 0, "mean_a": 0.0, "mean_b": 0.0, "delta": 0.0, "improved": 0, "improved_pct": 0.0}
    a = sum(r[0] for r in rows) / len(rows)
    b = sum(r[1] for r in rows) / len(rows)
    improved = sum(1 for r in rows if r[1] < r[0] - 0.05)
    return {
        "n": len(rows),
        "mean_a": round(a, 3),
        "mean_b": round(b, 3),
        "delta": round(b - a, 3),
        "improved": improved,
        "improved_pct": round(improved / len(rows), 3),
    }


def effectiveness(db: Session, user: User, cutoff_a: int = 8, cutoff_b: int = 12) -> Effectiveness:
    sa = {r.student_id: r.score for r in db.scalars(
        select(RiskScore).where(RiskScore.cutoff_week == cutoff_a, RiskScore.term_code == CURRENT_TERM,
                                RiskScore.model_version == MODEL_VERSION)).all()}
    sb = {r.student_id: r.score for r in db.scalars(
        select(RiskScore).where(RiskScore.cutoff_week == cutoff_b, RiskScore.term_code == CURRENT_TERM,
                                RiskScore.model_version == MODEL_VERSION)).all()}

    intervened_ids = set(db.scalars(
        scoped(select(Intervention.student_id).join(Student, Student.id == Intervention.student_id)
               .where(Intervention.status != "cancelled").distinct(), user)).all())

    int_rows: list[tuple[float, float]] = []
    cmp_rows: list[tuple[float, float]] = []
    for sid, score_a in sa.items():
        if sid not in sb:
            continue
        pair = (score_a, sb[sid])
        if sid in intervened_ids:
            int_rows.append(pair)
        elif score_a >= RISK_MEDIUM:  # nhóm so sánh: cùng mức rủi ro nhưng không can thiệp
            cmp_rows.append(pair)

    by_kind: list[dict] = []
    for kind, n in db.execute(
        scoped(
            select(Intervention.kind, func.count(Intervention.id))
            .join(Student, Student.id == Intervention.student_id)
            .where(Intervention.status == "done")
            .group_by(Intervention.kind),
            user,
        )
    ).all():
        by_kind.append({"kind": kind, "n": int(n)})

    return Effectiveness(
        cutoff_a=cutoff_a,
        cutoff_b=cutoff_b,
        intervened=_group_stats(int_rows),
        comparison=_group_stats(cmp_rows),
        by_kind=by_kind,
        caveat=(
            "Đây là so sánh mô tả trên dữ liệu quan sát, chưa phải bằng chứng nhân quả: "
            "nhóm được can thiệp có thể khác nhóm so sánh ở nhiều yếu tố chưa đo được. "
            "Muốn kết luận nhân quả cần thử nghiệm có nhóm đối chứng ngẫu nhiên."
        ),
    )


# ------------------------------------------------------------------ admin/users
def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.role, User.full_name)).all())


def advisor_options(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.role == "advisor", User.is_active.is_(True)).order_by(User.full_name)).all())


def band_label(band: str) -> str:
    return BAND_LABEL.get(band, band)
