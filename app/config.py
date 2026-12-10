"""Cấu hình trung tâm của ứng dụng.

Mọi thứ đọc từ biến môi trường (file .env) để khi deploy lên Render/Railway
chỉ cần set ENV, không sửa code.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- database
# Dev: SQLite nằm trong ./db/ew.sqlite3
# Prod: đặt DATABASE_URL=postgresql+psycopg://... (Render/Neon)
_RAW_DB_URL = os.getenv("DATABASE_URL", "").strip()
if _RAW_DB_URL.startswith("postgres://"):
    _RAW_DB_URL = _RAW_DB_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif _RAW_DB_URL.startswith("postgresql://") and "+psycopg" not in _RAW_DB_URL:
    _RAW_DB_URL = _RAW_DB_URL.replace("postgresql://", "postgresql+psycopg://", 1)

DATABASE_URL = _RAW_DB_URL or f"sqlite:///{(BASE_DIR / 'db' / 'ew.sqlite3').as_posix()}"

# ------------------------------------------------------------------ bảo mật
# BẮT BUỘC đổi khi deploy thật. Nếu không set, dùng key dev cố định.
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-doi-khi-deploy-8f2a1c")
SESSION_COOKIE = "ew_session"
SESSION_MAX_AGE = 8 * 60 * 60  # 8 giờ

# ------------------------------------------------------------------ nghiệp vụ
CURRENT_TERM = os.getenv("CURRENT_TERM", "HK1-2025")
TERM_WEEKS = 16
DEFAULT_CUTOFF = int(os.getenv("DEFAULT_CUTOFF", "8"))  # tuần chấm điểm mặc định
RISK_HIGH = 0.65
RISK_MEDIUM = 0.35

# Băng rủi ro -> nhãn hiển thị. Tuyệt đối không dùng chữ "sẽ bỏ học".
BAND_LABEL = {
    "high": "Nguy cơ cao",
    "medium": "Cần theo dõi",
    "low": "Ổn định",
}

INTERVENTION_KINDS = {
    "advising": "Cố vấn 1-1",
    "tutoring": "Hỗ trợ học tập / phụ đạo",
    "financial": "Hỗ trợ tài chính",
    "academic_plan": "Điều chỉnh kế hoạch học tập",
    "referral": "Chuyển tuyến (phòng CTCT-SV)",
}

INTERVENTION_STATUS = {
    "proposed": "Đề xuất",
    "in_progress": "Đang thực hiện",
    "done": "Đã hoàn tất",
    "cancelled": "Huỷ",
}

# ------------------------------------------------------------------- LLM
# Để trống OPENAI_API_KEY -> dùng narrative template (chạy offline 100%).
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
LLM_ENABLED = bool(OPENAI_API_KEY)
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))

MODEL_VERSION = os.getenv("MODEL_VERSION", "v1")
