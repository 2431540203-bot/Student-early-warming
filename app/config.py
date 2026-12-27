"""Cấu hình trung tâm của ứng dụng.

Mọi thứ đọc từ biến môi trường (file .env) để khi deploy lên Render/Railway
chỉ cần set ENV, không sửa code.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Tự đọc file .env (nếu có) để cấu hình OPENAI_API_KEY... không cần sửa code.
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env", override=False)
except ImportError:  # python-dotenv chưa cài -> vẫn chạy bằng biến môi trường của hệ thống
    pass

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
# Trên HTTPS (Render/Railway) đặt COOKIE_SECURE=1 để cookie chỉ gửi qua HTTPS.
SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0").strip().lower() in {"1", "true", "yes", "on"}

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
# Hỗ trợ cả OpenAI và Anthropic (Claude). Chỉ cần đặt 1 trong 2 key.
# Không có key nào -> dùng narrative template (chạy offline 100%).
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").strip()
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest").strip()

# Google Gemini (có gói miễn phí, chỉ cần tài khoản Google — ai.studio/apikey)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_BASE_URL = os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

# ai_provider: 'openai' | 'anthropic' | 'gemini' | 'none'  (ưu tiên biến môi trường LLM_PROVIDER nếu đặt)
_forced = os.getenv("LLM_PROVIDER", "").strip().lower()
if _forced in {"openai", "anthropic", "gemini"}:
    LLM_PROVIDER = _forced
elif OPENAI_API_KEY:
    LLM_PROVIDER = "openai"
elif ANTHROPIC_API_KEY:
    LLM_PROVIDER = "anthropic"
elif GEMINI_API_KEY:
    LLM_PROVIDER = "gemini"
else:
    LLM_PROVIDER = "none"

LLM_ENABLED = LLM_PROVIDER != "none"
LLM_PROVIDER_LABEL = {
    "openai": "OpenAI",
    "anthropic": "Anthropic Claude",
    "gemini": "Google Gemini",
    "none": "chưa cấu hình",
}[LLM_PROVIDER]
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))

MODEL_VERSION = os.getenv("MODEL_VERSION", "v1")
