"""Các trang HTML (server-side render)."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import llm, narrative, services
from app.config import (
    BASE_DIR,
    CURRENT_TERM,
    INTERVENTION_KINDS,
    LLM_ENABLED,
    LLM_PROVIDER_LABEL,
    MODEL_VERSION,
)
from app.db import get_db
from app.models import Explanation, Intervention, RiskScore, Student, User
from app.security import CurrentUser, hash_password, log_action, require_role
from app.templating import render

router = APIRouter()

AdminUser = Annotated[User, Depends(require_role("admin"))]
PAGE_SIZE = 25


def _not_found(request: Request, user: User):
    return render(
        request, "error.html", user=user, status_code=404, title="Không tìm thấy", code=404,
        message="Không tìm thấy dữ liệu, hoặc dữ liệu nằm ngoài phạm vi bạn được phép xem.",
    )


# ----------------------------------------------------------------- dashboard
@router.get("/")
def dashboard(
    request: Request,
    user: CurrentUser,
    db: Session = Depends(get_db),
    cutoff: int | None = Query(None),
):
    if not services.has_scores(db):
        return render(request, "dashboard.html", user=user, active="dashboard", empty=True,
                      title="Tổng quan", data=None, cutoff=cutoff or 8, max_band=1)

    current = cutoff if cutoff in services.CUTOFFS else 8
    data = services.dashboard(db, user, current)
    max_band = max(1, max(data.by_band.values()))
    return render(
        request, "dashboard.html", user=user, active="dashboard", title="Tổng quan",
        empty=False, data=data, cutoff=current, max_band=max_band,
        cutoffs=services.CUTOFFS, summary=narrative,
    )


# ------------------------------------------------------------------ worklist
@router.get("/students")
def worklist(
    request: Request,
    user: CurrentUser,
    db: Session = Depends(get_db),
    cutoff: int | None = Query(None),
    band: str | None = Query(None),
    q: str | None = Query(None),
    major: str | None = Query(None),
    page: int = Query(1, ge=1),
):
    current = cutoff if cutoff in services.CUTOFFS else 8
    total = services.worklist_count(db, user, cutoff=current, band=band, q=q, major=major)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages)
    rows = services.worklist_items(
        db, user, cutoff=current, band=band, q=q, major=major,
        limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE,
    )
    return render(
        request, "worklist.html", user=user, active="students", title="Danh sách rủi ro",
        rows=rows, total=total, page=page, pages=pages, cutoff=current, cutoffs=services.CUTOFFS,
        band=band or "", q=q or "", major=major or "", majors=services.majors(db, user),
        summary=narrative,
    )


# ------------------------------------------------------------- student detail
@router.get("/students/{student_id}")
def student_detail(
    request: Request,
    student_id: int,
    user: CurrentUser,
    db: Session = Depends(get_db),
    cutoff: int | None = Query(None),
):
    student = services.get_student(db, user, student_id)
    if student is None:
        return _not_found(request, user)

    scores = services.student_scores(db, student_id)
    if not scores:
        return _not_found(request, user)

    current = cutoff if cutoff in scores else (8 if 8 in scores else max(scores))
    score = scores[current]
    risk_drivers, protect_drivers = services.parse_drivers(score.drivers_json)

    exp = db.scalar(
        select(Explanation).where(Explanation.risk_score_id == score.id).order_by(Explanation.created_at.desc())
    )
    text = exp.text if exp else narrative.template_narrative(
        score=score.score, band=score.band, cutoff=current,
        risk_drivers=risk_drivers, protect_drivers=protect_drivers,
    )
    source = exp.source if exp else "template"

    log_action(db, user, "view_student", target_type="student", target_id=student.id,
               detail=f"cutoff={current}")
    db.commit()

    return render(
        request, "student_detail.html", user=user, active="students", title=student.full_name,
        s=student, score=score, cutoff=current, cutoffs=sorted(scores),
        history=[{"cutoff": c, "score": scores[c].score, "band": scores[c].band} for c in sorted(scores)],
        risk=risk_drivers, protect=protect_drivers,
        actions=narrative.actions_for_display(risk_drivers),
        explanation=text, explanation_source=source, llm_enabled=LLM_ENABLED,
        enrollments=services.student_enrollments(db, student_id),
        activity=services.student_activity(db, student_id),
        interventions=services.student_interventions(db, student_id),
        kinds=INTERVENTION_KINDS,
    )


@router.post("/students/{student_id}/interventions")
async def create_intervention(
    request: Request,
    student_id: int,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    student = services.get_student(db, user, student_id)
    if student is None:
        return _not_found(request, user)

    form = await request.form()
    kind = str(form.get("kind") or "advising")
    note = str(form.get("note") or "")[:1000]
    status_value = str(form.get("status") or "in_progress")
    if kind not in INTERVENTION_KINDS:
        kind = "advising"
    if status_value not in {"proposed", "in_progress", "done"}:
        status_value = "in_progress"

    score = db.scalar(
        select(RiskScore).where(RiskScore.student_id == student_id, RiskScore.cutoff_week == 8,
                                RiskScore.term_code == CURRENT_TERM)
    )
    db.add(Intervention(
        student_id=student_id, risk_score_id=score.id if score else None,
        kind=kind, note=note, status=status_value, created_by=user.id,
    ))
    log_action(db, user, "create_intervention", target_type="student", target_id=student_id,
               detail=f"kind={kind};status={status_value}")
    db.commit()
    return Response(status_code=303, headers={"Location": f"/students/{student_id}?cutoff=8#interventions"})


@router.post("/students/{student_id}/explain")
def explain_with_llm(
    request: Request,
    student_id: int,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    student = services.get_student(db, user, student_id)
    if student is None:
        return _not_found(request, user)

    scores = services.student_scores(db, student_id)
    score = scores.get(8) or (max(scores.values(), key=lambda s: s.cutoff_week) if scores else None)
    if score is None:
        return _not_found(request, user)

    risk_drivers, protect_drivers = services.parse_drivers(score.drivers_json)
    text, source = llm.generate(
        score=score.score, band=score.band, cutoff=score.cutoff_week,
        risk_drivers=risk_drivers, protect_drivers=protect_drivers,
    )
    if text is None:
        return Response(status_code=303, headers={"Location": f"/students/{student_id}?cutoff={score.cutoff_week}&msg=llm_off"})

    db.add(Explanation(risk_score_id=score.id, text=text, source=source))
    log_action(db, user, "llm_explanation", target_type="student", target_id=student_id)
    db.commit()
    return Response(status_code=303, headers={"Location": f"/students/{student_id}?cutoff={score.cutoff_week}&msg=llm_ok"})


# -------------------------------------------------------------- interventions
@router.get("/interventions")
def interventions_page(
    request: Request,
    user: CurrentUser,
    db: Session = Depends(get_db),
    status_filter: str | None = Query(None, alias="status"),
):
    rows = services.interventions_in_scope(db, user, status=status_filter)
    return render(
        request, "interventions.html", user=user, active="interventions", title="Can thiệp",
        items=rows, status_filter=status_filter or "",
        counts={s: sum(1 for i, _ in rows if i.status == s) for s in ["proposed", "in_progress", "done"]},
    )


@router.post("/interventions/{intervention_id}/status")
async def update_status(
    request: Request,
    intervention_id: int,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    item = db.get(Intervention, intervention_id)
    if item is None:
        return _not_found(request, user)
    if services.get_student(db, user, item.student_id) is None:
        return _not_found(request, user)

    form = await request.form()
    new_status = str(form.get("status") or "")
    if new_status in {"proposed", "in_progress", "done", "cancelled"}:
        item.status = new_status
        if new_status == "done":
            import datetime as dt

            item.closed_at = dt.datetime.now()
        item.outcome_note = str(form.get("outcome_note") or item.outcome_note)[:1000]
        log_action(db, user, "update_intervention", target_type="intervention", target_id=item.id,
                   detail=f"status={new_status}")
        db.commit()
    return Response(status_code=303, headers={"Location": "/interventions"})


# -------------------------------------------------------------- effectiveness
@router.get("/effectiveness")
def effectiveness_page(request: Request, user: CurrentUser, db: Session = Depends(get_db)):
    data = services.effectiveness(db, user)
    return render(request, "effectiveness.html", user=user, active="effectiveness",
                  title="Hiệu quả can thiệp", e=data)


# ---------------------------------------------------------------------- admin
@router.get("/admin/users")
def admin_users(request: Request, user: AdminUser, db: Session = Depends(get_db)):
    return render(request, "admin_users.html", user=user, active="admin", title="Người dùng",
                  users=services.list_users(db), advisors=services.advisor_options(db),
                  msg=request.query_params.get("msg"))


@router.post("/admin/users")
async def admin_create_user(request: Request, user: AdminUser, db: Session = Depends(get_db)):
    form = await request.form()
    email = str(form.get("email") or "").strip().lower()
    full_name = str(form.get("full_name") or "").strip()
    role = str(form.get("role") or "advisor")
    password = str(form.get("password") or "")

    if role not in {"admin", "advisor", "faculty"}:
        role = "advisor"
    if not email or "@" not in email or not full_name or len(password) < 8:
        return Response(status_code=303, headers={"Location": "/admin/users?msg=invalid"})
    from app.security import get_user_by_email

    if get_user_by_email(db, email) is not None:
        return Response(status_code=303, headers={"Location": "/admin/users?msg=exists"})

    from app.security import hash_password

    db.add(User(email=email, full_name=full_name, role=role, password_hash=hash_password(password)))
    log_action(db, user, "create_user", target_type="user", detail=f"{email};role={role}")
    db.commit()
    return Response(status_code=303, headers={"Location": "/admin/users?msg=created"})


@router.get("/admin/users/{user_id}")
def admin_user_edit(
    request: Request,
    user_id: int,
    user: AdminUser,
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None:
        return _not_found(request, user)
    return render(
        request, "admin_user_edit.html", user=user, active="admin", title=f"Sửa: {target.full_name}",
        target=target,
        student_count=int(db.scalar(select(func.count(Student.id)).where(Student.advisor_id == target.id)) or 0),
        intervention_count=int(
            db.scalar(select(func.count(Intervention.id)).where(Intervention.created_by == target.id)) or 0
        ),
        msg=request.query_params.get("msg"),
        roles={"admin": "Quản trị viên", "advisor": "Cố vấn học tập", "faculty": "Giảng viên"},
    )


@router.post("/admin/users/{user_id}")
async def admin_update_user(
    request: Request,
    user_id: int,
    user: AdminUser,
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None:
        return _not_found(request, user)

    form = await request.form()
    full_name = str(form.get("full_name") or "").strip()
    role = str(form.get("role") or target.role)
    new_password = str(form.get("password") or "").strip()
    is_active = form.get("is_active") == "on"

    if role not in {"admin", "advisor", "faculty"}:
        role = target.role
    if not full_name or (new_password and len(new_password) < 8):
        return Response(status_code=303, headers={"Location": f"/admin/users/{user_id}?msg=invalid"})

    # Không cho tự hạ quyền / tự khoá (tránh tự lọt ra khỏi hệ thống)
    if target.id == user.id and (role != target.role or not is_active):
        return Response(status_code=303, headers={"Location": f"/admin/users/{user_id}?msg=self"})

    # Phải còn ít nhất 1 quản trị viên đang hoạt động
    if target.role == "admin" and (role != "admin" or not is_active):
        other_admins = int(
            db.scalar(
                select(func.count(User.id)).where(
                    User.role == "admin", User.is_active.is_(True), User.id != target.id
                )
            ) or 0
        )
        if other_admins == 0:
            return Response(status_code=303, headers={"Location": f"/admin/users/{user_id}?msg=last_admin"})

    target.full_name = full_name
    target.role = role
    target.is_active = is_active
    if new_password:
        target.password_hash = hash_password(new_password)

    log_action(
        db, user, "update_user", target_type="user", target_id=target.id,
        detail=f"role={role};active={is_active};password={'reset' if new_password else 'unchanged'}",
    )
    db.commit()
    return Response(status_code=303, headers={"Location": f"/admin/users/{user_id}?msg=updated"})


@router.post("/admin/users/{user_id}/toggle")
def admin_toggle_user(request: Request, user_id: int, user: AdminUser, db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        return _not_found(request, user)
    if target.id == user.id:
        return Response(status_code=303, headers={"Location": "/admin/users?msg=self"})
    target.is_active = not target.is_active
    log_action(db, user, "toggle_user", target_type="user", target_id=target.id,
               detail=f"active={target.is_active}")
    db.commit()
    return Response(status_code=303, headers={"Location": "/admin/users?msg=toggled"})


@router.get("/admin/audit")
def admin_audit(request: Request, user: AdminUser, db: Session = Depends(get_db)):
    from app.models import AuditLog

    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200)).all()
    return render(request, "admin_audit.html", user=user, active="audit", title="Nhật ký truy cập", logs=rows)


# --------------------------------------------------------------------- method
def _read_artifact(name: str) -> dict | None:
    path = Path(BASE_DIR) / "artifacts" / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


@router.get("/method")
def method_page(request: Request, user: CurrentUser):
    return render(
        request, "method.html", user=user, active="method", title="Phương pháp & giới hạn",
        metrics=_read_artifact("metrics.json"),
        uci=_read_artifact("uci_benchmark.json"),
        model_version=MODEL_VERSION,
        llm_enabled=LLM_ENABLED,
        llm_provider=LLM_PROVIDER_LABEL,
    )


# --------------------------------------------------------------------- export
@router.get("/export/worklist.csv")
def export_worklist(
    request: Request,
    user: CurrentUser,
    db: Session = Depends(get_db),
    cutoff: int = Query(8),
):
    rows = services.worklist_items(db, user, cutoff=cutoff, limit=2000)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Mã SV", "Họ tên", "Lớp", "Ngành", "Điểm rủi ro", "Mức", "Yếu tố chính", "Can thiệp đang mở"])
    for r in rows:
        writer.writerow([
            r.student.code, r.student.full_name, r.student.cohort, r.student.major,
            f"{r.score.score:.4f}", services.band_label(r.score.band),
            (r.drivers[0]["text"] if r.drivers else ""), r.open_interventions,
        ])
    log_action(db, user, "export_worklist", detail=f"rows={len(rows)};cutoff={cutoff}")
    db.commit()
    data = "\ufeff" + buf.getvalue()  # BOM để Excel đọc đúng tiếng Việt
    return Response(
        content=data.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="worklist_tuan{cutoff}.csv"'},
    )
