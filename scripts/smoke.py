"""Kiểm tra khói: chạy server rồi test các route quan trọng.

Cách dùng:
    1. Terminal 1: python -m uvicorn app.main:app --reload
    2. Terminal 2: python scripts/smoke.py
"""
from __future__ import annotations

import sys

import httpx

BASE = "http://127.0.0.1:8000"
PASSWORD = "Demo@12345"
ok = 0
failed = 0


def check(name: str, cond: bool, extra: str = "") -> None:
    global ok, failed
    if cond:
        ok += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name} {extra}")


def login(email: str) -> httpx.Client:
    c = httpx.Client(base_url=BASE, follow_redirects=False, timeout=20)
    r = c.post("/login", data={"email": email, "password": PASSWORD})
    assert r.status_code == 303, f"login {email} -> {r.status_code}"
    return c


def main() -> None:
    print("\n== Không đăng nhập ==")
    anon = httpx.Client(base_url=BASE, follow_redirects=False, timeout=20)
    r = anon.get("/")
    check("GET / chuyển hướng tới /login", r.status_code == 303 and r.headers.get("location") == "/login")
    r = anon.get("/login")
    check("GET /login trả HTML", r.status_code == 200 and "Đăng nhập" in r.text)
    r = anon.post("/login", data={"email": "admin@univ.edu.vn", "password": "sai-mat-khau"})
    check("Sai mật khẩu bị từ chối", r.status_code == 200 and "không đúng" in r.text)

    print("\n== Vai trò admin ==")
    admin = login("admin@univ.edu.vn")
    r = admin.get("/")
    check("Dashboard 200", r.status_code == 200 and "Tổng quan cảnh báo" in r.text)
    r = admin.get("/students")
    check("Worklist 200", r.status_code == 200 and "Danh sách rủi ro" in r.text)
    r = admin.get("/students?band=high")
    check("Lọc nguy cơ cao", r.status_code == 200)

    r = admin.get("/students/1")
    check("Hồ sơ sinh viên 200", r.status_code == 200 and "Hồ sơ cảnh báo" in r.text)
    check("Có yếu tố rủi ro", "Vì sao bị xếp vào nhóm này" in r.text)
    check("Có giải thích", "Giải thích cho cố vấn" in r.text)

    r = admin.get("/students/1?cutoff=4")
    check("Mốc tuần 4 xem được", r.status_code == 200)

    r = admin.post("/students/1/interventions", data={"kind": "advising", "note": "Test smoke", "status": "in_progress"})
    check("Tạo can thiệp trả 303", r.status_code == 303)

    r = admin.get("/interventions")
    check("Trang can thiệp 200", r.status_code == 200 and "Test smoke" in r.text)

    r = admin.get("/effectiveness")
    check("Trang hiệu quả 200", r.status_code == 200 and "Hiệu quả can thiệp" in r.text)

    r = admin.get("/method")
    check("Trang phương pháp 200", r.status_code == 200 and "Recall@K" in r.text)

    r = admin.get("/admin/users")
    check("Quản lý user 200", r.status_code == 200 and "Tạo tài khoản" in r.text)

    r = admin.get("/admin/audit")
    check("Nhật ký 200", r.status_code == 200 and "Nhật ký truy cập" in r.text)

    r = admin.get("/export/worklist.csv?cutoff=8")
    check("Xuất CSV", r.status_code == 200 and "Mã SV" in r.text)

    r = admin.get("/students/999999")
    check("Sinh viên không tồn tại -> 404", r.status_code == 404 and "Mã lỗi 404" in r.text)

    print("\n== Vai trò cố vấn (phân quyền) ==")
    adv = login("coVan01@univ.edu.vn")
    r = adv.get("/")
    check("Dashboard cố vấn 200", r.status_code == 200)
    check("Không thấy menu Người dùng", "/admin/users" not in r.text)
    r = adv.get("/admin/users")
    check("Cố vấn vào /admin/users -> 403", r.status_code == 403)

    # tìm 1 sinh viên của cố vấn này và 1 sinh viên của cố vấn khác
    from sqlalchemy import select

    sys.path.insert(0, ".")
    from app.db import SessionLocal
    from app.models import Student, User

    with SessionLocal() as db:
        adv_user = db.scalar(select(User).where(User.email == "coVan01@univ.edu.vn"))
        mine = db.scalars(select(Student).where(Student.advisor_id == adv_user.id).limit(1)).first()
        other = db.scalars(select(Student).where(Student.advisor_id != adv_user.id).limit(1)).first()

    if mine:
        r = adv.get(f"/students/{mine.id}")
        check("Xem được SV của mình", r.status_code == 200, f"(id={mine.id})")
    if other:
        r = adv.get(f"/students/{other.id}")
        check("KHÔNG xem được SV của cố vấn khác", r.status_code == 404, f"(id={other.id} -> {r.status_code})")

    print("\n== Vai trò giảng viên ==")
    fac = login("giangVien01@univ.edu.vn")
    r = fac.get("/students")
    check("Giảng viên xem worklist 200", r.status_code == 200)

    print(f"\nKết quả: {ok} pass, {failed} fail\n")

    # dọn dữ liệu test để không làm bẩn demo
    from sqlalchemy import delete

    sys.path.insert(0, ".")
    from app.db import SessionLocal
    from app.models import Intervention

    with SessionLocal() as db:
        db.execute(delete(Intervention).where(Intervention.note == "Test smoke"))
        db.commit()

    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
