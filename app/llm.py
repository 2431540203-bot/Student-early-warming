"""Lớp LLM (tuỳ chọn) — hỗ trợ OpenAI, Anthropic Claude và Google Gemini.

Guardrail:
- Chỉ gửi SỐ LIỆU ĐÃ ẨN DANH: không tên, không mã SV, không email, không mã lớp.
- Prompt hệ thống cấm khẳng định sinh viên "sẽ bỏ học", cấm đưa lời khuyên y tế/pháp lý.
- Output bị kiểm tra độ dài; lỗi/timeout -> tự động rơi về template.
- Kết quả được cache trong DB (bảng explanations) để không gọi lại.

Cấu hình (chỉ cần 1 trong 3):
  OPENAI_API_KEY=...            (tuỳ chọn OPENAI_MODEL, OPENAI_BASE_URL)
  ANTHROPIC_API_KEY=...         (tuỳ chọn ANTHROPIC_MODEL, ANTHROPIC_BASE_URL)
  GEMINI_API_KEY=...            (tuỳ chọn GEMINI_MODEL, GEMINI_BASE_URL) — có gói miễn phí
  LLM_PROVIDER=openai|anthropic|gemini (tuỳ chọn, khi đặt nhiều key)
"""
from __future__ import annotations

import logging

import httpx

from app.config import (
    ANTHROPIC_API_KEY,
    ANTHROPIC_BASE_URL,
    ANTHROPIC_MODEL,
    BAND_LABEL,
    GEMINI_API_KEY,
    GEMINI_BASE_URL,
    GEMINI_MODEL,
    LLM_ENABLED,
    LLM_PROVIDER,
    LLM_TIMEOUT,
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
    OPENAI_MODEL,
)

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


def _user_message(score: float, band: str, cutoff: int, risk_drivers: list[dict], protect_drivers: list[dict]) -> str:
    return f"Dữ liệu: {_payload(score, band, cutoff, risk_drivers, protect_drivers)}"


def _clean(text: str | None) -> str | None:
    text = (text or "").strip()
    if not text or len(text) > 1600:
        return None
    return text


def _generate_openai(prompt: str) -> str | None:
    body = {
        "model": OPENAI_MODEL,
        "temperature": 0.2,
        "max_tokens": 320,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }
    with httpx.Client(timeout=LLM_TIMEOUT) as client:
        resp = client.post(
            f"{OPENAI_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
            json=body,
        )
    resp.raise_for_status()
    data = resp.json()
    return _clean(data["choices"][0]["message"]["content"])


def _generate_anthropic(prompt: str) -> str | None:
    body = {
        "model": ANTHROPIC_MODEL,
        "max_tokens": 400,
        "temperature": 0.2,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": prompt}],
    }
    with httpx.Client(timeout=LLM_TIMEOUT) as client:
        resp = client.post(
            f"{ANTHROPIC_BASE_URL.rstrip('/')}/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=body,
        )
    resp.raise_for_status()
    data = resp.json()
    blocks = data.get("content") or []
    text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
    return _clean(text)


def _generate_gemini(prompt: str) -> str | None:
    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 400},
    }
    with httpx.Client(timeout=LLM_TIMEOUT) as client:
        resp = client.post(
            f"{GEMINI_BASE_URL.rstrip('/')}/v1beta/models/{GEMINI_MODEL}:generateContent",
            headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
            json=body,
        )
    resp.raise_for_status()
    data = resp.json()
    candidates = data.get("candidates") or []
    parts = (candidates[0].get("content", {}).get("parts") if candidates else []) or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    return _clean(text)


def generate(
    *, score: float, band: str, cutoff: int, risk_drivers: list[dict], protect_drivers: list[dict]
) -> tuple[str | None, str]:
    """Trả về (text, source). source = 'llm' hoặc 'none' nếu không gọi được."""
    if not LLM_ENABLED:
        return None, "none"

    prompt = _user_message(score, band, cutoff, risk_drivers, protect_drivers)
    try:
        if LLM_PROVIDER == "anthropic":
            text = _generate_anthropic(prompt)
        elif LLM_PROVIDER == "gemini":
            text = _generate_gemini(prompt)
        else:
            text = _generate_openai(prompt)
    except Exception as exc:  # noqa: BLE001 - mọi lỗi mạng/parse đều fallback
        log.warning("LLM call failed (provider=%s): %s", LLM_PROVIDER, exc)
        return None, "none"

    if text is None:
        return None, "none"
    return text, "llm"
