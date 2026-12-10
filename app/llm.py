"""Lớp LLM (tuỳ chọn).

Guardrail:
- Chỉ gửi SỐ LIỆU ĐÃ ẨN DANH: không tên, không mã SV, không email, không mã lớp.
- Prompt hệ thống cấm khẳng định sinh viên "sẽ bỏ học", cấm đưa lời khuyên y tế/pháp lý.
- Output bị kiểm tra độ dài; lỗi/timeout -> tự động rơi về template.
- Kết quả được cache trong DB (bảng explanations) để không gọi lại.
"""
from __future__ import annotations

import logging

import httpx

from app.config import BAND_LABEL, LLM_ENABLED, LLM_TIMEOUT, OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Bạn là trợ lý cho cố vấn học tập tại một trường đại học Việt Nam. "
    "Nhiệm vụ: giải thích ngắn gọn vì sao một sinh viên được xếp vào nhóm có nguy cơ, "
    "dựa ĐÚNG trên các số liệu được cung cấp, và gợi ý 2-3 hành động can thiệp cụ thể.\n"
    "Quy tắc bắt buộc:\n"
    "1. Trả lời bằng tiếng Việt, tối đa 130 từ, giọng trung tính, tôn trọng sinh viên.\n"
    "2. Không khẳng định chắc chắn sinh viên sẽ bỏ học; dùng từ 'nguy cơ', 'có thể'.\n"
    "3. Không bịa thêm số liệu không có trong dữ liệu đầu vào.\n"
    "4. Không đưa lời khuyên y tế, pháp lý hoặc tài chính cá nhân.\n"
    "5. Không nhắc lại tên, mã sinh viên hay thông tin định danh.\n"
    "6. Kết thúc bằng một câu nhắc rằng đây là công cụ hỗ trợ, quyết định thuộc về cố vấn."
)


def _payload(score: float, band: str, cutoff: int, risk_drivers: list[dict], protect_drivers: list[dict]) -> dict:
    """Chỉ những trường được phép gửi ra ngoài (allow-list, không blacklist)."""
    return {
        "cutoff_week": cutoff,
        "risk_probability_pct": round(score * 100),
        "risk_band": BAND_LABEL.get(band, band),
        "risk_factors": [{"label": d.get("label", ""), "observed": d.get("text", "")} for d in risk_drivers[:4]],
        "protective_factors": [{"label": d.get("label", ""), "observed": d.get("text", "")} for d in protect_drivers[:2]],
    }


def generate(
    *, score: float, band: str, cutoff: int, risk_drivers: list[dict], protect_drivers: list[dict]
) -> tuple[str | None, str]:
    """Trả về (text, source). source = 'llm' hoặc 'none' nếu không gọi được."""
    if not LLM_ENABLED:
        return None, "none"

    body = {
        "model": OPENAI_MODEL,
        "temperature": 0.2,
        "max_tokens": 320,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Dữ liệu: {_payload(score, band, cutoff, risk_drivers, protect_drivers)}"},
        ],
    }
    try:
        with httpx.Client(timeout=LLM_TIMEOUT) as client:
            resp = client.post(
                f"{OPENAI_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
                json=body,
            )
        resp.raise_for_status()
        text = (resp.json()["choices"][0]["message"]["content"] or "").strip()
    except Exception as exc:  # noqa: BLE001 - mọi lỗi mạng/parse đều fallback
        log.warning("LLM call failed: %s", exc)
        return None, "none"

    if not text or len(text) > 1600:
        return None, "none"
    return text, "llm"
