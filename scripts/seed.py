"""Seed: xoá sạch DB, tạo user demo, rồi sinh dữ liệu học vụ.

Chạy: python scripts/seed.py
Sau đó: python -m ml.train
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Console Windows mặc định cp1252 -> ép UTF-8 để in tiếng Việt không lỗi
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import select  # noqa: E402

from app import models  # noqa: E402
from app.config import CURRENT_TERM  # noqa: E402
from app.db import engine, init_db, session_scope  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402
from ml.generate_data import generate  # noqa: E402

DEMO_PASSWORD = "Demo@12345"

ADVISORS = [
    ("coVan01@univ.edu.vn", "Nguyễn Thu Hà"),
    ("coVan02@univ.edu.vn", "Trần Quang Minh"),
    ("coVan03@univ.edu.vn", "Lê Thị Ngọc"),
    ("coVan04@univ.edu.vn", "Phạm Văn Dũng"),
    ("coVan05@univ.edu.vn", "Hoàng Mai Anh"),
    ("coVan06@univ.edu.vn", "Vũ Đức Thắng"),
]

FACULTY = [
    ("giangVien01@univ.edu.vn", "Đỗ Thanh Tùng"),
    ("giangVien02@univ.edu.vn", "Bùi Thị Lan"),
]


def main() -> None:
    # xoá toàn bộ bảng (chỉ dùng cho dev/demo)
    models.Base.metadata.drop_all(bind=engine)
    init_db()

    with session_scope() as db:
        admin = User(
            email="admin@univ.edu.vn",
            full_name="Quản trị hệ thống",
            password_hash=hash_password(DEMO_PASSWORD),
            role="admin",
        )
        db.add(admin)

        advisors = [
            User(email=e, full_name=n, password_hash=hash_password(DEMO_PASSWORD), role="advisor")
            for e, n in ADVISORS
        ]
        db.add_all(advisors)

        faculty = [
            User(email=e, full_name=n, password_hash=hash_password(DEMO_PASSWORD), role="faculty")
            for e, n in FACULTY
        ]
        db.add_all(faculty)
        db.flush()

        advisor_ids = [u.id for u in advisors]

        stats = generate(db, n_students=420, seed=42, advisors=advisor_ids)

        # gán giảng viên cho các môn
        courses = db.scalars(select(models.Course)).all()
        for i, c in enumerate(courses):
            c.lecturer_id = faculty[i % len(faculty)].id

    print("=" * 62)
    print("SEED XONG")
    print("=" * 62)
    print(f"  Kỳ học            : {CURRENT_TERM}")
    print(f"  Sinh viên         : {stats['students']}")
    print(f"  Môn học           : {stats['courses']}")
    print(f"  Dòng hoạt động    : {stats['activity_rows']}")
    print(f"  Can thiệp mô phỏng: {stats['interventions']}")
    print(f"  Tỉ lệ bỏ học      : {stats['dropout_rate'] * 100:.1f}%")
    print()
    print("  TÀI KHOẢN DEMO (mật khẩu chung: %s)" % DEMO_PASSWORD)
    print("  admin@univ.edu.vn        -> admin")
    print("  coVan01@univ.edu.vn      -> cố vấn (chỉ thấy SV của mình)")
    print("  giangVien01@univ.edu.vn  -> giảng viên")
    print()
    print("  Bước tiếp theo: python -m ml.train")


if __name__ == "__main__":
    main()
