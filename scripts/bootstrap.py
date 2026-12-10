"""Khởi động lần đầu: chỉ seed + train nếu database còn trống.

Dùng cho deploy (Render/Railway) vì ổ đĩa miễn phí là tạm thời — mỗi lần
container khởi động lại, dữ liệu demo được tạo lại tự động.

Chạy: python scripts/bootstrap.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import func, select  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.models import User  # noqa: E402


def main() -> None:
    init_db()
    with SessionLocal() as db:
        n_users = db.scalar(select(func.count(User.id))) or 0
    if n_users:
        print(f"[bootstrap] Đã có {n_users} tài khoản — bỏ qua seed.")
        return

    print("[bootstrap] Database trống, tạo dữ liệu demo...")
    from scripts import seed as seed_script
    from ml import train as train_script

    seed_script.main()
    train_script.main()
    print("[bootstrap] Xong.")


if __name__ == "__main__":
    main()
