"""Sinh lời giải thích + gợi ý can thiệp.

Hai lớp:
1. Template (luôn chạy, offline 100%, deterministic) -> nguồn sự thật tối thiểu.
2. LLM (tuỳ chọn) -> diễn đạt tự nhiên hơn, nhưng phải qua guardrail và có fallback.

Nguyên tắc: LLM không được "phán" sinh viên sẽ bỏ học, chỉ được mô tả rủi ro và
gợi ý hành động cho cố vấn.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.config import BAND_LABEL, INTERVENTION_KINDS


@dataclass(frozen=True)
class Action:
    action: str
    owner: str
    kind: str


# Playbook: yếu tố rủi ro -> hành động. Đây là "kiến thức trường", không phải AI bịa.
PLAYBOOK: dict[str, Action] = {
    "silent_weeks": Action("Liên hệ trong 48 giờ để tìm lý do vắng mặt (ốm, việc làm thêm, gia đình)", "Cố vấn học tập", "advising"),
    "login_per_week": Action("Nhắc lịch học + kiểm tra rào cản truy cập LMS", "Cố vấn học tập", "advising"),
    "active_minutes_per_week": Action("Rà soát thời khoá biểu, cân nhắc giảm tải tín chỉ", "Cố vấn học tập", "academic_plan"),
    "engagement_trend": Action("Hỏi thăm nguyên nhân tụt tương tác trong 2 tuần gần nhất", "Cố vấn học tập", "advising"),
    "submission_rate": Action("Lập kế hoạch nộp bài theo tuần và nhắc hạn", "Trung tâm hỗ trợ học tập", "tutoring"),
    "midterm_fail_count": Action("Đăng ký phụ đạo các môn có điểm giữa kỳ dưới 5", "Trung tâm hỗ trợ học tập", "tutoring"),
    "midterm_mean": Action("Xếp lịch trao đổi với giảng viên bộ môn", "Giảng viên cố vấn", "tutoring"),
    "midterm_min": Action("Ưu tiên cứu môn yếu nhất trước khi quá muộn", "Trung tâm hỗ trợ học tập", "tutoring"),
    "attendance_rate": Action("Kiểm tra trùng lịch / vấn đề đi lại và nhắc chuyên cần", "Cố vấn học tập", "advising"),
    "tuition_arrears_flag": Action("Tư vấn giãn thời hạn học phí và quỹ hỗ trợ sinh viên", "Phòng Công tác Sinh viên", "financial"),
    "prev_gpa": Action("Rà soát điều kiện tiên quyết, xây dựng lộ trình học lại", "Cố vấn học tập", "academic_plan"),
    "prev_failed_credits": Action("Lập kế hoạch học lại các tín chỉ đã trượt", "Cố vấn học tập", "academic_plan"),
    "resources_per_login": Action("Gợi ý lộ trình học liệu phù hợp trình độ", "Trung tâm hỗ trợ học tập", "tutoring"),
    "video_completion": Action("Chỉ ra các video còn dở và đề xuất thứ tự xem", "Trung tâm hỗ trợ học tập", "tutoring"),
    "forum_posts_per_week": Action("Mời vào nhóm học tập / câu lạc bộ bộ môn", "Cố vấn học tập", "advising"),
    "scholarship_flag": Action("Duy trì điều kiện học bổng, tránh mất suất", "Phòng Công tác Sinh viên", "financial"),
    "credits_registered": Action("Rà soát khối lượng tín chỉ so với năng lực học kỳ", "Cố vấn học tập", "academic_plan"),
}


def suggest_actions(risk_drivers: list[dict], limit: int = 3) -> list[Action]:
    """Gợi ý hành động từ các yếu tố rủi ro, đã loại trùng theo loại can thiệp."""
    out: list[Action] = []
    seen: set[str] = set()
    for d in risk_drivers:
        act = PLAYBOOK.get(d.get("f", ""))
        if act and act.action not in seen:
            seen.add(act.action)
            out.append(act)
        if len(out) >= limit:
            break
    if not out:
        out.append(Action("Gặp cố vấn để rà soát tình hình học tập", "Cố vấn học tập", "advising"))
    return out


def template_narrative(*, score: float, band: str, cutoff: int, risk_drivers: list[dict], protect_drivers: list[dict]) -> str:
    pct = round(score * 100)
    reasons = [d["text"] for d in risk_drivers[:3] if d.get("text")]
    reasons_txt = "; ".join(reasons) if reasons else "các chỉ số học tập chưa có điểm nổi bật"
    protect = [d["text"] for d in protect_drivers[:1] if d.get("text")]
    protect_txt = f" Điểm tích cực: {protect[0].lower()}." if protect else ""
    actions = suggest_actions(risk_drivers)
    action_txt = " ".join(f"({i + 1}) {a.action} — {a.owner}." for i, a in enumerate(actions))

    return (
        f"Với dữ liệu tới hết tuần {cutoff}, mô hình ước tính mức nguy cơ {pct}% — nhóm "
        f"“{BAND_LABEL.get(band, band)}”. Ba yếu tố đóng góp nhiều nhất: {reasons_txt}.{protect_txt} "
        f"Đề xuất ưu tiên: {action_txt} "
        f"Lưu ý: đây là ước lượng hỗ trợ ra quyết định, không phải kết luận về năng lực hay ý chí của sinh viên."
    )


def summary_line(risk_drivers: list[dict]) -> str:
    """Một dòng ngắn để hiển thị trong bảng danh sách."""
    if not risk_drivers:
        return "Chưa đủ dữ liệu nổi bật"
    return risk_drivers[0].get("text", "")


def actions_for_display(risk_drivers: list[dict]) -> list[dict]:
    return [
        {"action": a.action, "owner": a.owner, "kind": a.kind, "kind_label": INTERVENTION_KINDS.get(a.kind, a.kind)}
        for a in suggest_actions(risk_drivers)
    ]
