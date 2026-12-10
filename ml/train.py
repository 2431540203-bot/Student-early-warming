"""Train model cảnh báo sớm + chấm điểm theo lô (batch scoring).

Chạy:  python -m ml.train

Triết lý:
- 3 model cho 3 mốc (tuần 4 / 8 / 12) -> vẽ được "đường cong cảnh báo sớm".
- Model chính = Logistic Regression (giải thích được chính xác từng sinh viên).
- Model đối chứng = Gradient Boosting (để so sánh, không dùng để giải thích).
- Metric chính = Recall@K với K = năng lực cố vấn mỗi tuần, không chỉ AUC.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete, select, update

from app.config import BASE_DIR, CURRENT_TERM, MODEL_VERSION, RISK_HIGH, RISK_MEDIUM
from app.db import init_db, session_scope
from app.models import Enrollment, Intervention, RiskScore, Student, WeeklyActivity
from ml.features import FEATURE_LABELS, build_features, humanize

CUTOFFS = [4, 8, 12]
ARTIFACT_DIR = BASE_DIR / "artifacts"
ADVISOR_CAPACITY = 0.15  # 15% sinh viên mỗi tuần là mức cố vấn xử lý được


def features_for(cutoff: int) -> list[str]:
    """Tuần 4 chưa có điểm giữa kỳ -> KHÔNG đưa feature điểm vào (tránh leakage)."""
    from ml.features import FEATURES

    midterm = {"midterm_mean", "midterm_min", "midterm_fail_count"}
    return [f for f in FEATURES if not (cutoff < 8 and f in midterm)]


def load_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    with session_scope() as db:
        students = pd.read_sql(
            select(Student.id, Student.prev_gpa, Student.prev_failed_credits, Student.tuition_arrears,
                   Student.scholarship, Student.dropped_out).where(
                Student.id.in_(select(WeeklyActivity.student_id).where(WeeklyActivity.term_code == CURRENT_TERM))
            ),
            db.connection(),
        )
        activity = pd.read_sql(
            select(WeeklyActivity.student_id, WeeklyActivity.week, WeeklyActivity.logins,
                   WeeklyActivity.active_minutes, WeeklyActivity.resources_viewed,
                   WeeklyActivity.submissions_due, WeeklyActivity.submissions_on_time,
                   WeeklyActivity.video_completion, WeeklyActivity.forum_posts)
            .where(WeeklyActivity.term_code == CURRENT_TERM),
            db.connection(),
        )
        enroll = pd.read_sql(
            select(Enrollment.student_id, Enrollment.midterm_score, Enrollment.attendance_rate),
            db.connection(),
        )
    return students, activity, enroll


def make_pipeline(kind: str) -> Pipeline:
    if kind == "lr":
        clf = LogisticRegression(max_iter=3000, C=1.0, solver="lbfgs")
    else:
        clf = GradientBoostingClassifier(n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.9, random_state=7)
    return Pipeline([("scaler", StandardScaler()), ("clf", clf)])


def evaluate(model: Pipeline, X: pd.DataFrame, y: pd.Series) -> dict:
    proba = model.predict_proba(X)[:, 1]
    k = max(1, int(round(len(y) * ADVISOR_CAPACITY)))
    order = np.argsort(-proba)
    top = np.zeros(len(y), dtype=bool)
    top[order[:k]] = True
    return {
        "roc_auc": round(float(roc_auc_score(y, proba)), 4),
        "pr_auc": round(float(average_precision_score(y, proba)), 4),
        "brier": round(float(brier_score_loss(y, proba)), 4),
        "base_rate": round(float(y.mean()), 4),
        "k": k,
        "recall_at_k": round(float(recall_score(y, top, zero_division=0)), 4),
        "precision_at_k": round(float(precision_score(y, top, zero_division=0)), 4),
    }


def main() -> None:
    init_db()
    ARTIFACT_DIR.mkdir(exist_ok=True)
    students, activity, enroll = load_frames()
    if students.empty:
        raise SystemExit("Chưa có dữ liệu. Chạy trước: python scripts/seed.py")

    y_all = students.set_index("id")["dropped_out"].astype(int)
    metrics: dict = {
        "term_code": CURRENT_TERM,
        "model_version": MODEL_VERSION,
        "n_students": int(len(students)),
        "base_rate": round(float(y_all.mean()), 4),
        "advisor_capacity_pct": ADVISOR_CAPACITY,
        "cutoffs": {},
    }

    for cutoff in CUTOFFS:
        feats = features_for(cutoff)
        X_all = build_features(students, activity, enroll, cutoff)[["student_id", *feats]]
        X = X_all[feats].astype(float)
        y = y_all.reindex(X_all["student_id"]).to_numpy()

        X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, random_state=7, stratify=y)

        lr = make_pipeline("lr").fit(X_tr, y_tr)
        gb = make_pipeline("gb").fit(X_tr, y_tr)
        m_lr = evaluate(lr, X_te, pd.Series(y_te))
        m_gb = evaluate(gb, X_te, pd.Series(y_te))

        # refit trên toàn bộ dữ liệu để chấm điểm production
        lr_full = make_pipeline("lr").fit(X, y)
        joblib.dump({"pipeline": lr_full, "features": feats, "cutoff": cutoff}, ARTIFACT_DIR / f"model_w{cutoff}.joblib")

        # ---------------- chấm điểm + SHAP-like cho từng sinh viên
        scaler = lr_full.named_steps["scaler"]
        coef = lr_full.named_steps["clf"].coef_[0]
        proba = lr_full.predict_proba(X)[:, 1]
        Z = scaler.transform(X)
        contrib = Z * coef  # log-odds contribution

        rows: list[RiskScore] = []
        for i, sid in enumerate(X_all["student_id"].tolist()):
            p = float(proba[i])
            drivers = sorted(
                (
                    {
                        "f": feats[j],
                        "label": FEATURE_LABELS.get(feats[j], feats[j]),
                        "text": humanize(feats[j], float(X.iloc[i, j])),
                        "c": round(float(contrib[i, j]), 4),
                    }
                    for j in range(len(feats))
                ),
                key=lambda d: -d["c"],
            )
            positive = [d for d in drivers if d["c"] > 0][:4]
            negative = [d for d in reversed(drivers) if d["c"] < 0][:2]
            band = "high" if p >= RISK_HIGH else ("medium" if p >= RISK_MEDIUM else "low")
            rows.append(
                RiskScore(
                    student_id=int(sid), term_code=CURRENT_TERM, cutoff_week=cutoff,
                    score=round(p, 4), band=band, model_version=MODEL_VERSION,
                    drivers_json=json.dumps({"risk": positive, "protect": negative}, ensure_ascii=False),
                )
            )

        with session_scope() as db:
            db.execute(delete(RiskScore).where(
                RiskScore.term_code == CURRENT_TERM,
                RiskScore.cutoff_week == cutoff,
                RiskScore.model_version == MODEL_VERSION,
            ))
            db.add_all(rows)

        global_importance = sorted(
            ({"f": feats[j], "label": FEATURE_LABELS.get(feats[j], feats[j]), "coef": round(float(coef[j]), 4)} for j in range(len(feats))),
            key=lambda d: -abs(d["coef"]),
        )[:8]

        metrics["cutoffs"][str(cutoff)] = {
            "features": feats,
            "logistic_regression": m_lr,
            "gradient_boosting": m_gb,
            "global_importance": global_importance,
        }
        print(f"[w{cutoff:>2}] LR  auc={m_lr['roc_auc']:.3f} pr={m_lr['pr_auc']:.3f} recall@{m_lr['k']}={m_lr['recall_at_k']:.2f}")
        print(f"[w{cutoff:>2}] GB  auc={m_gb['roc_auc']:.3f} pr={m_gb['pr_auc']:.3f} recall@{m_gb['k']}={m_gb['recall_at_k']:.2f}")

    # gắn can thiệp với lần chấm điểm tuần 8 (để trang hiệu quả so sánh được)
    with session_scope() as db:
        scores = db.scalars(select(RiskScore).where(RiskScore.cutoff_week == 8)).all()
        by_student = {s.student_id: s.id for s in scores}
        for sid, score_id in by_student.items():
            db.execute(update(Intervention).where(
                Intervention.student_id == sid, Intervention.risk_score_id.is_(None)
            ).values(risk_score_id=score_id))

    (ARTIFACT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nĐã lưu model + metrics vào {ARTIFACT_DIR}")
    print(f"Tỉ lệ bỏ học trong dữ liệu mô phỏng: {metrics['base_rate'] * 100:.1f}%")


if __name__ == "__main__":
    main()
