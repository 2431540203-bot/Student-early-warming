"""Fixture dùng DB SQLite tạm, seed dữ liệu tối thiểu để test nhanh."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Phải set biến môi trường TRƯỚC khi import app.*
# Đặt DB test trong ./db/ (thuộc project, đã gitignore) vì một số môi trường chặn ghi thư mục temp hệ thống.
(ROOT / "db").mkdir(exist_ok=True)
# Dọn DB test của các lần chạy trước (nếu còn sót do file bị giữ)
for _old in (ROOT / "db").glob("_test_*"):
    if _old.is_dir():
        shutil.rmtree(_old, ignore_errors=True)
_TMP = Path(tempfile.mkdtemp(dir=ROOT / "db", prefix="_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["COOKIE_SECURE"] = "0"
os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("LLM_PROVIDER", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402
from app.config import CURRENT_TERM, MODEL_VERSION  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.security import hash_password  # noqa: E402

PASSWORD = "Test@12345"


@pytest.fixture(scope="session", autouse=True)
def _cleanup_temp_db():
    yield
    try:
        from app.db import engine

        engine.dispose()
    except Exception:  # noqa: BLE001
        pass
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(scope="session", autouse=True)
def data():
    init_db()
    with SessionLocal() as db:
        admin = models.User(email="admin@test.vn", full_name="Admin Test", password_hash=hash_password(PASSWORD), role="admin")
        adv1 = models.User(email="adv1@test.vn", full_name="Cố vấn Một", password_hash=hash_password(PASSWORD), role="advisor")
        adv2 = models.User(email="adv2@test.vn", full_name="Cố vấn Hai", password_hash=hash_password(PASSWORD), role="advisor")
        fac = models.User(email="fac@test.vn", full_name="Giảng viên Một", password_hash=hash_password(PASSWORD), role="faculty")
        temp = models.User(email="temp@test.vn", full_name="Tài khoản tạm", password_hash=hash_password(PASSWORD), role="advisor")
        db.add_all([admin, adv1, adv2, fac, temp])
        db.flush()

        course = models.Course(code="INT2203", name="Cấu trúc dữ liệu", credits=4, term_code=CURRENT_TERM, lecturer_id=fac.id)
        db.add(course)
        db.flush()

        s1 = models.Student(
            code="SV0001", full_name="Nguyễn Văn A", cohort="K20", major="Khoa học máy tính",
            email="a@sv.vn", entry_year=2022, advisor_id=adv1.id, prev_gpa=2.1, prev_failed_credits=3,
            scholarship=False, tuition_arrears=5_000_000, dropped_out=True,
        )
        s2 = models.Student(
            code="SV0002", full_name="Trần Thị B", cohort="K21", major="Kỹ thuật phần mềm",
            email="b@sv.vn", entry_year=2023, advisor_id=adv2.id, prev_gpa=3.2, prev_failed_credits=0,
            scholarship=True, tuition_arrears=0, dropped_out=False,
        )
        db.add_all([s1, s2])
        db.flush()

        # Chỉ s1 học môn này -> giảng viên chỉ thấy s1 (kiểm tra scope theo môn dạy)
        db.add(models.Enrollment(student_id=s1.id, course_id=course.id, midterm_score=4.5, attendance_rate=0.6))

        drivers = json.dumps(
            {"risk": [{"f": "login_per_week", "label": "Số lần đăng nhập LMS mỗi tuần",
                       "text": "Đăng nhập LMS 0.5 lần/tuần", "c": 1.2}], "protect": []},
            ensure_ascii=False,
        )
        for s, score, band in ((s1, 0.9, "high"), (s2, 0.2, "low")):
            for cutoff in (4, 8, 12):
                db.add(models.RiskScore(
                    student_id=s.id, term_code=CURRENT_TERM, cutoff_week=cutoff, score=score,
                    band=band, model_version=MODEL_VERSION, drivers_json=drivers,
                ))

        db.add(models.Intervention(
            student_id=s1.id, kind="advising", note="Gọi điện lần 1", status="in_progress", created_by=adv1.id,
        ))
        db.commit()
        return {
            "admin": admin.id, "adv1": adv1.id, "adv2": adv2.id, "fac": fac.id, "temp": temp.id,
            "s1": s1.id, "s2": s2.id,
        }


@pytest.fixture()
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def login(client, email: str, password: str = PASSWORD):
    r = client.post("/login", data={"email": email, "password": password}, follow_redirects=False)
    assert r.status_code == 303, f"login failed: {r.status_code}"
    return r
