"""Đặc trưng point-in-time.

NGUYÊN TẮC SỐ 1: hàm build_features chỉ được đọc dữ liệu có week <= cutoff.
Nếu vi phạm, model sẽ "nhìn thấy tương lai" và AUC đẹp giả tạo.
"""
from __future__ import annotations

from typing import Iterable

import pandas as pd

FEATURES: list[str] = [
    "login_per_week",
    "active_minutes_per_week",
    "submission_rate",
    "video_completion",
    "forum_posts_per_week",
    "resources_per_login",
    "engagement_trend",
    "silent_weeks",
    "attendance_rate",
    "midterm_mean",
    "midterm_min",
    "midterm_fail_count",
    "prev_gpa",
    "prev_failed_credits",
    "tuition_arrears_flag",
    "scholarship_flag",
    "credits_registered",
]

FEATURE_LABELS: dict[str, str] = {
    "login_per_week": "Số lần đăng nhập LMS mỗi tuần",
    "active_minutes_per_week": "Thời gian học trên LMS mỗi tuần",
    "submission_rate": "Tỉ lệ nộp bài đúng hạn",
    "video_completion": "Mức độ hoàn thành học liệu video",
    "forum_posts_per_week": "Số bài thảo luận mỗi tuần",
    "resources_per_login": "Số học liệu xem mỗi lần đăng nhập",
    "engagement_trend": "Xu hướng tương tác (tuần gần nhất so với nửa đầu)",
    "silent_weeks": "Số tuần không đăng nhập",
    "attendance_rate": "Tỉ lệ chuyên cần",
    "midterm_mean": "Điểm giữa kỳ trung bình",
    "midterm_min": "Điểm giữa kỳ thấp nhất",
    "midterm_fail_count": "Số môn có điểm giữa kỳ dưới trung bình",
    "prev_gpa": "GPA học kỳ trước",
    "prev_failed_credits": "Số tín chỉ đã trượt trước đó",
    "tuition_arrears_flag": "Còn nợ học phí",
    "scholarship_flag": "Đang nhận học bổng",
    "credits_registered": "Số tín chỉ đăng ký trong kỳ",
}


def build_features(students: pd.DataFrame, activity: pd.DataFrame, enroll: pd.DataFrame, cutoff_week: int) -> pd.DataFrame:
    """Trả về DataFrame: student_id + FEATURES."""
    act = activity[activity["week"] <= cutoff_week].copy()
    enr = enroll.copy()

    # -------- tương tác LMS
    g = act.groupby("student_id")
    agg = pd.DataFrame(
        {
            "login_per_week": g["logins"].sum() / cutoff_week,
            "active_minutes_per_week": g["active_minutes"].sum() / cutoff_week,
            "forum_posts_per_week": g["forum_posts"].sum() / cutoff_week,
        }
    )

    due = g["submissions_due"].sum()
    ontime = g["submissions_on_time"].sum()
    agg["submission_rate"] = (ontime / due.replace(0, pd.NA)).fillna(1.0)

    agg["video_completion"] = g["video_completion"].mean()
    logins = g["logins"].sum()
    agg["resources_per_login"] = (g["resources_viewed"].sum() / logins.replace(0, pd.NA)).fillna(0.0)

    # xu hướng: trung bình 2 tuần gần nhất / trung bình 4 tuần đầu
    recent = act[act["week"] >= cutoff_week - 1].groupby("student_id")["logins"].mean()
    early = act[act["week"] <= min(4, cutoff_week)].groupby("student_id")["logins"].mean()
    agg["engagement_trend"] = (recent / early.replace(0, pd.NA)).fillna(0.0).clip(upper=3.0)

    active_weeks = act[act["logins"] > 0].groupby("student_id")["week"].nunique()
    agg["silent_weeks"] = cutoff_week - active_weeks.reindex(agg.index).fillna(0)

    # -------- chuyên cần & điểm (chỉ enrollment đã có điểm giữa kỳ)
    eg = enr.groupby("student_id")
    agg["attendance_rate"] = eg["attendance_rate"].mean()
    agg["midterm_mean"] = eg["midterm_score"].mean()
    agg["midterm_min"] = eg["midterm_score"].min()
    agg["midterm_fail_count"] = enr.assign(bad=(enr["midterm_score"] < 5.0).astype(int)).groupby("student_id")["bad"].sum()
    agg["credits_registered"] = eg.size().astype(float) * 3  # xấp xỉ 3 TC/môn

    # -------- nền từ học kỳ trước
    base = students.set_index("id")[["prev_gpa", "prev_failed_credits", "tuition_arrears", "scholarship"]].copy()
    base["tuition_arrears_flag"] = (base.pop("tuition_arrears") > 0).astype(float)
    base["scholarship_flag"] = base.pop("scholarship").astype(float)

    out = base.join(agg, how="left")
    out = out.reindex(columns=FEATURES)
    out = out.fillna(out.median(numeric_only=True)).fillna(0.0)
    out.insert(0, "student_id", out.index)
    return out.reset_index(drop=True)


def build_label(students: pd.DataFrame) -> pd.Series:
    return students.set_index("id")["dropped_out"].astype(int)


def recent_activity_frame(activity: pd.DataFrame, student_id: int, cutoff_week: int) -> list[dict]:
    rows = activity[(activity["student_id"] == student_id) & (activity["week"] <= cutoff_week)].sort_values("week")
    return rows.to_dict("records")


def humanize(feature: str, value: float) -> str:
    """Biến 1 feature thành câu tiếng Việt cho cố vấn đọc."""
    labels = {
        "login_per_week": f"Đăng nhập LMS {value:.1f} lần/tuần",
        "active_minutes_per_week": f"Thời gian học trên LMS {value:.0f} phút/tuần",
        "submission_rate": f"Tỉ lệ nộp bài đúng hạn {value * 100:.0f}%",
        "video_completion": f"Hoàn thành video học liệu {value * 100:.0f}%",
        "forum_posts_per_week": f"Thảo luận {value:.2f} bài/tuần",
        "resources_per_login": f"Xem {value:.1f} học liệu mỗi lần đăng nhập",
        "engagement_trend": f"Tương tác tuần gần nhất bằng {value * 100:.0f}% mức đầu kỳ",
        "silent_weeks": f"Không đăng nhập {value:.0f} tuần",
        "attendance_rate": f"Chuyên cần {value * 100:.0f}%",
        "midterm_mean": f"Điểm giữa kỳ trung bình {value:.1f}/10",
        "midterm_min": f"Điểm giữa kỳ thấp nhất {value:.1f}/10",
        "midterm_fail_count": f"{value:.0f} môn dưới 5.0 điểm giữa kỳ",
        "prev_gpa": f"GPA kỳ trước {value:.2f}/4",
        "prev_failed_credits": f"Đã trượt {value:.0f} tín chỉ trước đó",
        "tuition_arrears_flag": "Còn nợ học phí",
        "scholarship_flag": "Đang nhận học bổng",
        "credits_registered": f"Đăng ký {value:.0f} tín chỉ",
    }
    return labels.get(feature, f"{feature} = {value:.2f}")


def ordered_features() -> Iterable[str]:
    return FEATURES
