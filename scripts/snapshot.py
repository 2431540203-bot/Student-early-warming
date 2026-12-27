"""Chụp ảnh giao diện để đưa vào báo cáo/slide.

Cần server đang chạy (python -m uvicorn app.main:app) và Chrome/Edge trên máy.
Chạy: python scripts/snapshot.py
Ảnh lưu vào ./shots/
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

BASE = "http://127.0.0.1:8000"
STATIC = (ROOT / "app" / "static").as_uri()
OUT = ROOT / "shots"

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_browser() -> str:
    for p in CHROME_CANDIDATES:
        if Path(p).exists():
            return p
    raise SystemExit("Không tìm thấy Chrome/Edge.")


def top_risk_student() -> int | None:
    """Chọn sinh viên rủi ro cao nhất để ảnh chụp có nội dung đại diện."""
    try:
        from sqlalchemy import select

        from app.db import SessionLocal
        from app.models import RiskScore

        with SessionLocal() as db:
            return db.scalar(
                select(RiskScore.student_id)
                .where(RiskScore.cutoff_week == 8)
                .order_by(RiskScore.score.desc())
                .limit(1)
            )
    except Exception as exc:  # noqa: BLE001
        print(f"(không đọc được DB: {exc})")
        return None


def shoot(browser: str, name: str, url: str, client: httpx.Client | None, height: int = 1150) -> None:
    if client is None:
        html = httpx.get(BASE + url, timeout=30).text
    else:
        r = client.get(url)
        html = r.text
    html = html.replace('href="/static/', f'href="{STATIC}/').replace('src="/static/', f'src="{STATIC}/')

    tmp = OUT / f"_{name}.html"
    tmp.write_text(html, encoding="utf-8")
    png = OUT / f"{name}.png"
    cmd = [
        browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--force-device-scale-factor=1", f"--window-size=1440,{height}",
        f"--screenshot={png}", tmp.as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, timeout=90)
    status = "OK " if png.exists() else "FAIL"
    if not png.exists():
        print(res.stderr.decode(errors="replace")[:400])
    print(f"{status} {name:14} {png.name}")
    tmp.unlink(missing_ok=True)


def main() -> None:
    browser = find_browser()
    OUT.mkdir(exist_ok=True)

    # 1) trang đăng nhập: client riêng, chưa có cookie
    shoot(browser, "login", "/login", client=None, height=900)

    # 2) các trang cần đăng nhập
    client = httpx.Client(base_url=BASE, follow_redirects=False, timeout=30)
    if client.post("/login", data={"email": "admin@univ.edu.vn", "password": "Demo@12345"}).status_code != 303:
        raise SystemExit("Đăng nhập thất bại — server đã chạy chưa?")

    sid = top_risk_student() or 1
    pages = [
        ("dashboard", "/", 1150),
        ("worklist", "/students", 1150),
        ("student", f"/students/{sid}", 1500),
        ("interventions", "/interventions", 1150),
        ("effectiveness", "/effectiveness", 1000),
        ("method", "/method", 2100),
        ("admin_users", "/admin/users", 1150),
        ("admin_user_edit", "/admin/users/1", 1150),
    ]
    for name, path, height in pages:
        shoot(browser, name, path, client, height=height)

    print(f"\nẢnh đã lưu vào {OUT}")


if __name__ == "__main__":
    main()
