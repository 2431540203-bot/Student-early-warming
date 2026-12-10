"""Sinh dữ liệu mô phỏng một học kỳ 16 tuần cho ~420 sinh viên.

Vì sao phải mô phỏng thay vì random thuần:
- Mỗi sinh viên có 2 biến ẩn: năng lực (ability) và tính kỷ luật (conscientiousness).
- Một số sinh viên gặp "cú sốc" (ốm, việc làm thêm, chuyện gia đình) ở một tuần
  bất kỳ -> tương tác LMS tụt dần. Model không thấy cú sốc, chỉ thấy hành vi,
  đúng như bài toán thật.
- Có nhóm được can thiệp từ tuần 9 và một phần trong đó hồi phục -> tạo dữ liệu
  cho trang "hiệu quả can thiệp".

Chạy: python -m ml.generate_data   (hoặc gọi từ scripts/seed.py)
"""
from __future__ import annotations

import datetime as dt
import math
import random

from sqlalchemy.orm import Session

from app.config import CURRENT_TERM, TERM_WEEKS
from app.models import Course, Enrollment, Intervention, Student, WeeklyActivity

HO = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý"]
DEM = ["Văn", "Thị", "Minh", "Gia", "Hồng", "Anh", "Quang", "Đức", "Thanh", "Ngọc", "Tuấn", "Khánh", "Bảo", "Hải", "Thu", "Mỹ"]
TEN = ["An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Hải", "Hiếu", "Hoa", "Hùng", "Huy", "Khánh", "Lan", "Linh", "Long", "Mai", "Minh", "Nam", "Nga", "Ngân", "Nhung", "Phong", "Phúc", "Quân", "Quỳnh", "Sơn", "Tâm", "Thảo", "Thắng", "Thư", "Trang", "Trung", "Tú", "Vân", "Vy", "Yến"]

MAJORS = [
    "Khoa học máy tính",
    "Kỹ thuật phần mềm",
    "Hệ thống thông tin",
    "Trí tuệ nhân tạo",
    "An toàn thông tin",
    "Thương mại điện tử",
]

COURSES = [
    ("INT2203", "Cấu trúc dữ liệu và giải thuật", 4),
    ("INT2204", "Lập trình hướng đối tượng", 3),
    ("MAT1093", "Đại số tuyến tính", 3),
    ("MAT1041", "Giải tích 1", 4),
    ("INT2215", "Lập trình nâng cao", 3),
    ("INT3401", "Trí tuệ nhân tạo", 3),
    ("INT3306", "Phát triển ứng dụng web", 3),
    ("INT3310", "Cơ sở dữ liệu", 3),
    ("INT3404", "Xử lý ảnh", 3),
    ("INT3130", "Mạng máy tính", 3),
    ("INT3506", "Kiến trúc phần mềm", 3),
    ("PHI1006", "Triết học Mác - Lênin", 3),
    ("ENG1001", "Tiếng Anh B1", 3),
    ("ECO1001", "Kinh tế học đại cương", 3),
]

SCHOLARSHIP_P = 0.12
ARREARS_P = 0.13


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _student_name(rng: random.Random) -> str:
    return f"{rng.choice(HO)} {rng.choice(DEM)} {rng.choice(TEN)}"


def generate(db: Session, *, n_students: int = 420, seed: int = 42, advisors: list[int] | None = None) -> dict:
    """Tạo courses, students, enrollments, weekly activity, interventions.

    Trả về thống kê để in ra console.
    """
    rng = random.Random(seed)
    advisors = advisors or []

    # ---------------------------------------------------------- courses
    courses: list[Course] = []
    for code, name, credits in COURSES:
        c = Course(code=code, name=name, credits=credits, term_code=CURRENT_TERM)
        db.add(c)
        courses.append(c)
    db.flush()

    # --------------------------------------------------------- students
    students: list[Student] = []
    intervened_rows: list[dict] = []

    for i in range(1, n_students + 1):
        ability = rng.gauss(0, 1)          # biến ẩn: năng lực
        discipline = rng.gauss(0, 1)       # biến ẩn: kỷ luật
        has_shock = rng.random() < 0.22
        shock_week = rng.randint(3, 13) if has_shock else 999
        shock_strength = rng.uniform(0.7, 1.6) if has_shock else 0.0

        scholarship = rng.random() < SCHOLARSHIP_P
        arrears = 0.0
        if rng.random() < ARREARS_P:
            arrears = round(rng.uniform(2_000_000, 18_000_000), -5)
        prev_gpa = round(_clip(rng.gauss(2.75 + 0.45 * ability, 0.45), 0.4, 4.0), 2)
        prev_failed = 0 if prev_gpa >= 2.0 else rng.randint(2, 9)

        cohort = rng.choice(["K20", "K21", "K22", "K23"])
        entry_year = 2025 - int(cohort[1:])
        st = Student(
            code=f"SV{i:04d}",
            full_name=_student_name(rng),
            cohort=cohort,
            major=rng.choice(MAJORS),
            email=f"sv{i:04d}@sv.edu.vn",
            entry_year=entry_year,
            advisor_id=rng.choice(advisors) if advisors else None,
            prev_gpa=prev_gpa,
            prev_failed_credits=prev_failed,
            scholarship=scholarship,
            tuition_arrears=arrears,
        )
        db.add(st)
        db.flush()  # cần id ngay để gắn enrollment / activity
        students.append(st)

        # ------- mô phỏng 16 tuần
        base_login = math.exp(1.15 + 0.52 * discipline + 0.22 * ability)
        weekly: list[dict] = []
        for week in range(1, TERM_WEEKS + 1):
            if week >= shock_week:
                decay = math.exp(-0.22 * shock_strength * (week - shock_week))
            else:
                decay = 1.0
            noise = rng.uniform(0.85, 1.15)
            m = decay * noise

            logins = _poisson(rng, max(0.15, base_login * m))
            active_minutes = int(logins * rng.uniform(17, 44))
            resources = int(logins * rng.uniform(0.6, 1.7))
            due = rng.choice([0, 1, 1, 2])
            p_submit = _clip(0.12 + 0.36 * _sigmoid(discipline + 0.3 * ability), 0.05, 0.98) * min(1.0, decay + 0.25)
            on_time = sum(1 for _ in range(due) if rng.random() < p_submit)
            video = _clip(rng.gauss(0.52 + 0.17 * discipline, 0.18) * min(1.0, decay + 0.3), 0.0, 1.0)
            posts = _poisson(rng, max(0.0, 0.55 * math.exp(0.28 * discipline) * decay))
            weekly.append(
                dict(week=week, logins=logins, active_minutes=active_minutes, resources_viewed=resources,
                     submissions_due=due, submissions_on_time=on_time, video_completion=round(video, 3),
                     forum_posts=posts)
            )

        avg_m = sum(1 for w in weekly if w["logins"] > 0) / TERM_WEEKS

        # ------- điểm giữa kỳ (tuần 8) chịu ảnh hưởng của cú sốc
        shock_penalty = 0.0
        if has_shock and shock_week <= 8:
            shock_penalty = 0.55 * shock_strength
        midterm = _clip(rng.gauss(6.35 + 1.05 * ability + 0.55 * discipline - shock_penalty, 1.35), 0.0, 10.0)
        attendance = _clip(0.55 + 0.2 * discipline + 0.1 * ability + 0.25 * avg_m, 0.15, 1.0)

        # ------- can thiệp từ tuần 9 (chỉ một phần sinh viên rủi ro)
        risk_index = (
            -3.10
            - 1.05 * ability
            - 0.85 * discipline
            + (1.45 if has_shock else 0.0)
            + (1.05 if midterm < 4.0 else 0.0)
            + (0.9 if attendance < 0.72 else 0.0)
            + (0.55 if arrears > 0 else 0.0)
            + (0.55 if prev_gpa < 2.0 else 0.0)
            - (0.45 if scholarship else 0.0)
        )
        p_drop = _sigmoid(risk_index)
        will_drop = rng.random() < p_drop

        intervened = False
        responded = False
        if p_drop > 0.42 and rng.random() < 0.6:
            intervened = True
            responded = rng.random() < 0.65

        # áp hiệu ứng can thiệp lên 8 tuần cuối (nếu hồi phục)
        if responded:
            for w in weekly[8:]:
                w["logins"] = int(round(w["logins"] * 2.6))
                w["active_minutes"] = int(w["active_minutes"] * 1.9)
                w["resources_viewed"] = int(w["resources_viewed"] * 1.3)
                w["forum_posts"] += 1 if rng.random() < 0.6 else 0
                w["video_completion"] = round(_clip(w["video_completion"] * 1.6 + 0.08, 0, 1), 3)
                w["submissions_on_time"] = min(w["submissions_due"], w["submissions_on_time"] + (1 if rng.random() < 0.85 else 0))
            p_drop = _sigmoid(risk_index - 1.6)

        st.dropped_out = bool(rng.random() < p_drop)

        # ------- enrollments (5 môn)
        chosen = rng.sample(courses, 5)
        for c in chosen:
            sub_penalty = shock_penalty * rng.uniform(0.6, 1.3)
            score = _clip(midterm + rng.gauss(0, 1.1) - sub_penalty * 0.6, 0.0, 10.0)
            att = _clip(attendance + rng.gauss(0, 0.07), 0.0, 1.0)
            db.add(Enrollment(student_id=st.id, course_id=c.id,
                              midterm_score=round(score, 2), attendance_rate=round(att, 3)))

        for w in weekly:
            db.add(WeeklyActivity(student_id=st.id, term_code=CURRENT_TERM, **w))

        if intervened:
            intervened_rows.append(dict(student=st, responded=responded, p_drop=p_drop))

    db.flush()

    # ------------------------------------------------------ interventions
    kinds = ["advising", "tutoring", "financial", "academic_plan"]
    for i, row in enumerate(intervened_rows):
        st: Student = row["student"]
        kind = rng.choice(kinds)
        done = rng.random() < 0.55
        db.add(
            Intervention(
                student_id=st.id,
                risk_score_id=None,
                kind=kind,
                note={
                    "advising": "Gặp cố vấn, rà soát kế hoạch học kỳ và lý do vắng mặt.",
                    "tutoring": "Đăng ký phụ đạo môn Giải tích, 2 buổi/tuần.",
                    "financial": "Hướng dẫn giãn thời hạn học phí và quỹ hỗ trợ sinh viên.",
                    "academic_plan": "Điều chỉnh còn 4 môn, giảm tải để tập trung môn tiên quyết.",
                }[kind],
                status="done" if done else "in_progress",
                created_by=st.advisor_id,
                created_at=dt.datetime(2025, 10, 20, 9, 0) + dt.timedelta(hours=i),
                closed_at=dt.datetime(2025, 11, 15, 16, 0) if done else None,
                outcome_note="Sinh viên quay lại học đều hơn sau 2 tuần." if done else "",
            )
        )

    db.flush()
    n_drop = sum(1 for s in students if s.dropped_out)
    return {
        "students": len(students),
        "courses": len(courses),
        "activity_rows": len(students) * TERM_WEEKS,
        "interventions": len(intervened_rows),
        "dropped_out": n_drop,
        "dropout_rate": round(n_drop / max(1, len(students)), 3),
    }


def _poisson(rng: random.Random, lam: float) -> int:
    """Lấy mẫu Poisson bằng thuật toán Knuth (lam nhỏ, đủ nhanh)."""
    if lam <= 0:
        return 0
    l_exp = math.exp(-lam)
    k, p = 0, 1.0
    while True:
        p *= rng.random()
        if p <= l_exp:
            return k
        k += 1
        if k > 60:
            return k
