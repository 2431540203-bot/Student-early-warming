"""Kiểm chứng mô hình trên dữ liệu THẬT (bộ UCI — 4.424 sinh viên Bồ Đào Nha).

Vì sao có script này:
- App demo chạy trên dữ liệu mô phỏng (có log LMS theo tuần + can thiệp), nhưng
  hội đồng sẽ hỏi "mô hình này chạy trên dữ liệu thật thì sao?".
- Bộ UCI có dữ liệu học vụ thật theo học kỳ (điểm, tín chỉ, học phí, học bổng),
  không có log LMS theo tuần. Vì vậy ta kiểm chứng ở mức "sau học kỳ 1" —
  đúng mức thông tin mà bộ dữ liệu có.

Kết quả ghi ra artifacts/uci_benchmark.json để trang Phương pháp hiển thị.

Chạy: python -m ml.benchmark_uci
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "students_dropout.csv"
OUT_PATH = ROOT / "artifacts" / "uci_benchmark.json"

CAPACITY = [50, 100, 200, 400]

# Không đưa vào mô hình: thông tin nhạy cảm/định danh (xem mục guardrail trong báo cáo).
SENSITIVE = ["Gender", "Nacionality", "Marital status", "International", "Educational special needs"]


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep=";")
    df.columns = [c.strip() for c in df.columns]
    return df


def feature_sets(df: pd.DataFrame) -> dict[str, list[str]]:
    sem2 = [c for c in df.columns if "2nd sem" in c]
    drop = {"Target", *SENSITIVE}
    sem1 = [c for c in df.columns if c not in sem2 and c not in drop]
    return {
        "sem1_only": sem1,
        "sem1_plus_sem2": [c for c in df.columns if c not in drop],
    }


def cv_predictions(X: pd.DataFrame, y: np.ndarray) -> np.ndarray:
    pipe = Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=3000))])
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    return cross_val_predict(pipe, X, y, cv=cv, method="predict_proba")[:, 1]


def capacity_table(y: np.ndarray, proba: np.ndarray) -> list[dict]:
    order = np.argsort(-proba)
    total_pos = int(y.sum())
    out = []
    for k in CAPACITY:
        chosen = order[:k]
        caught = int(y[chosen].sum())
        out.append(
            {
                "k": k,
                "caught": caught,
                "recall": round(caught / total_pos, 3),
                "precision": round(caught / k, 3),
                "lift": round((caught / k) / (total_pos / len(y)), 2),
            }
        )
    return out


def calibration_table(y: np.ndarray, proba: np.ndarray, bins: int = 5) -> list[dict]:
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for i in range(bins):
        mask = (proba >= edges[i]) & (proba < edges[i + 1] if i < bins - 1 else proba <= edges[i + 1])
        if mask.sum() == 0:
            continue
        out.append(
            {
                "range": f"{edges[i]:.2f}-{edges[i + 1]:.2f}",
                "n": int(mask.sum()),
                "predicted": round(float(proba[mask].mean()), 3),
                "actual": round(float(y[mask].mean()), 3),
            }
        )
    return out


def top_coefficients(X: pd.DataFrame, y: np.ndarray, limit: int = 10) -> list[dict]:
    pipe = Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=3000))])
    pipe.fit(X, y)
    coef = pipe.named_steps["clf"].coef_[0]
    names = list(X.columns)
    pairs = sorted(zip(names, coef), key=lambda p: -abs(p[1]))[:limit]
    return [{"feature": n, "coef": round(float(c), 3), "direction": "tăng nguy cơ" if c > 0 else "giảm nguy cơ"} for n, c in pairs]


def main() -> None:
    if not CSV_PATH.exists():
        raise SystemExit(f"Không thấy dữ liệu thật: {CSV_PATH}\nĐặt file students_dropout.csv vào thư mục data/.")

    df = load(CSV_PATH)
    y = (df["Target"] == "Dropout").astype(int).to_numpy()
    sets = feature_sets(df)

    print(f"Dữ liệu thật: {len(df)} sinh viên, {df.shape[1]} cột")
    print(f"Tỉ lệ bỏ học (Target = Dropout): {y.mean() * 100:.1f}%\n")

    result: dict = {
        "dataset": "UCI — Predict students' dropout and academic success",
        "n_students": int(len(df)),
        "n_features_raw": int(df.shape[1]),
        "base_rate": round(float(y.mean()), 4),
        "label_definition": "Dropout = 1; Graduate và Enrolled = 0",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "variants": {},
    }

    for name, cols in sets.items():
        X = df[cols].astype(float)
        proba = cv_predictions(X, y)
        k = 200
        order = np.argsort(-proba)
        top = np.zeros(len(y), dtype=bool)
        top[order[:k]] = True
        variant = {
            "n_features": len(cols),
            "roc_auc": round(float(roc_auc_score(y, proba)), 4),
            "pr_auc": round(float(average_precision_score(y, proba)), 4),
            "brier": round(float(brier_score_loss(y, proba)), 4),
            f"recall_at_{k}": round(float(recall_score(y, top, zero_division=0)), 4),
            f"precision_at_{k}": round(float(precision_score(y, top, zero_division=0)), 4),
            "capacity": capacity_table(y, proba),
            "calibration": calibration_table(y, proba),
        }
        result["variants"][name] = variant
        print(f"[{name:16}] {len(cols):2d} đặc trưng  AUC={variant['roc_auc']:.3f}  PR-AUC={variant['pr_auc']:.3f}  Brier={variant['brier']:.3f}")

    result["top_features"] = top_coefficients(df[sets["sem1_only"]].astype(float), y)

    print("\nNăng lực phát hiện (dùng chỉ dữ liệu học kỳ 1):")
    print(f"{'K':>5} {'Bắt được':>10} {'Recall':>8} {'Precision':>10} {'Lift':>6}")
    for row in result["variants"]["sem1_only"]["capacity"]:
        print(f"{row['k']:>5} {row['caught']:>10} {row['recall']:>8.2f} {row['precision']:>10.2f} {row['lift']:>6.2f}x")

    print("\nHệ số mô hình (chuẩn hoá):")
    for f in result["top_features"][:6]:
        print(f"  {f['coef']:+.3f}  {f['feature']}")

    OUT_PATH.parent.mkdir(exist_ok=True)
    OUT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nĐã ghi {OUT_PATH}")


if __name__ == "__main__":
    main()
