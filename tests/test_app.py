"""Test end-to-end các luồng quan trọng: auth, phân quyền, nghiệp vụ, quản trị user."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User
from app.security import verify_password

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "Test@12345"


def login(client, email: str, password: str = PASSWORD):
    r = client.post("/login", data={"email": email, "password": password}, follow_redirects=False)
    assert r.status_code == 303, f"login thất bại cho {email}: {r.status_code}"
    return r


# ------------------------------------------------------------------ auth
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_anonymous_redirect(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_bad_login(client):
    r = client.post("/login", data={"email": "admin@test.vn", "password": "sai-mat-khau"})
    assert r.status_code == 200
    assert "không đúng" in r.text


def test_login_admin(client):
    login(client, "admin@test.vn")
    r = client.get("/")
    assert r.status_code == 200
    assert "Xin chào" in r.text


# ------------------------------------------------------------- phân quyền
def test_advisor_scope(client, data):
    login(client, "adv1@test.vn")
    r = client.get("/students")
    assert r.status_code == 200
    assert "SV0001" in r.text and "SV0002" not in r.text

    assert client.get(f"/students/{data['s1']}").status_code == 200
    assert client.get(f"/students/{data['s2']}").status_code == 404
    assert client.get("/admin/users").status_code == 403
    assert client.get(f"/admin/users/{data['adv2']}").status_code == 403


def test_faculty_scope(client, data):
    login(client, "fac@test.vn")
    r = client.get("/students")
    assert r.status_code == 200
    assert "SV0001" in r.text and "SV0002" not in r.text
    assert client.get(f"/students/{data['s1']}").status_code == 200
    assert client.get(f"/students/{data['s2']}").status_code == 404


# ---------------------------------------------------------------- nghiệp vụ
def test_admin_pages_render(client):
    login(client, "admin@test.vn")
    for path in ["/", "/students", "/students?band=high", "/interventions", "/effectiveness",
                 "/method", "/admin/users", "/admin/audit"]:
        r = client.get(path)
        assert r.status_code == 200, f"{path} -> {r.status_code}"


def test_student_detail_empty_state_ok(client, data):
    admin_login = client.post("/login", data={"email": "admin@test.vn", "password": PASSWORD}, follow_redirects=False)
    assert admin_login.status_code == 303
    r = client.get(f"/students/{data['s2']}")
    assert r.status_code == 200
    assert "Vì sao bị xếp vào nhóm này" in r.text


def test_create_intervention(client, data):
    login(client, "adv1@test.vn")
    r = client.post(
        f"/students/{data['s1']}/interventions",
        data={"kind": "tutoring", "note": "Test tạo can thiệp", "status": "in_progress"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    r = client.get(f"/students/{data['s1']}")
    assert "Test tạo can thiệp" in r.text


def test_export_csv(client, data):
    login(client, "admin@test.vn")
    r = client.get("/export/worklist.csv?cutoff=8")
    assert r.status_code == 200
    assert "Mã SV" in r.text
    assert "SV0001" in r.text


def test_method_shows_uci_benchmark(client):
    login(client, "admin@test.vn")
    r = client.get("/method")
    assert r.status_code == 200
    uci_file = ROOT / "artifacts" / "uci_benchmark.json"
    if uci_file.exists():
        assert "Kiểm chứng trên dữ liệu thật" in r.text


def test_llm_fallback_without_keys(client):
    """Không cấu hình key nào -> generate trả (None, 'none') để dùng mẫu cố định."""
    from app import llm

    text, source = llm.generate(score=0.8, band="high", cutoff=8, risk_drivers=[], protect_drivers=[])
    assert text is None
    assert source == "none"


# ------------------------------------------------------------ quản lý user
def test_user_edit_role_and_password(client, data):
    login(client, "admin@test.vn")

    r = client.get(f"/admin/users/{data['temp']}")
    assert r.status_code == 200
    assert "Sửa tài khoản" in r.text

    # mật khẩu quá ngắn bị từ chối
    r = client.post(
        f"/admin/users/{data['temp']}",
        data={"full_name": "Tài khoản tạm", "role": "faculty", "password": "ngan", "is_active": "on"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "msg=invalid" in r.headers["location"]

    # cập nhật hợp lệ
    r = client.post(
        f"/admin/users/{data['temp']}",
        data={"full_name": "Tài khoản đã sửa", "role": "faculty", "password": "NewPass@123", "is_active": "on"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "msg=updated" in r.headers["location"]

    with SessionLocal() as db:
        u = db.get(User, data["temp"])
        assert u.full_name == "Tài khoản đã sửa"
        assert u.role == "faculty"
        assert verify_password("NewPass@123", u.password_hash)

    # đăng nhập bằng mật khẩu mới
    fresh = client
    fresh.post("/logout")
    r = fresh.post("/login", data={"email": "temp@test.vn", "password": "NewPass@123"}, follow_redirects=False)
    assert r.status_code == 303


def test_admin_cannot_change_own_role(client, data):
    login(client, "admin@test.vn")
    r = client.post(
        f"/admin/users/{data['admin']}",
        data={"full_name": "Admin Test", "role": "advisor", "is_active": "on"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "msg=self" in r.headers["location"]
    with SessionLocal() as db:
        assert db.get(User, data["admin"]).role == "admin"


def test_admin_users_list_has_edit_link(client, data):
    login(client, "admin@test.vn")
    r = client.get("/admin/users")
    assert r.status_code == 200
    assert f"/admin/users/{data['adv1']}" in r.text
