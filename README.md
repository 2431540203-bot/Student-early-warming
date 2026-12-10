# Cảnh báo sớm sinh viên có nguy cơ bỏ học

Sản phẩm web cho cố vấn học tập: phát hiện sớm sinh viên có nguy cơ sa sút/bỏ học từ **tuần 4**, giải thích **vì sao**, gợi ý **can thiệp gì**, và **theo dõi hiệu quả** sau can thiệp.

> Đề bài: AI20K-004 — AI Dự Báo & Cảnh Báo Sớm Sinh Viên Có Nguy Cơ Bỏ Học.
> Dữ liệu trong repo là **dữ liệu mô phỏng** theo cấu trúc dữ liệu thật của trường, không phải sinh viên thật.

---

## 1. Chạy trong 3 phút

```bash
python scripts/seed.py      # tạo 420 sinh viên + 1 học kỳ 16 tuần + tài khoản demo
python -m ml.train          # huấn luyện 3 mô hình (tuần 4/8/12) + chấm điểm
python -m uvicorn app.main:app --reload --port 8000
```

Mở http://127.0.0.1:8000 — hoặc nhấn đúp `run.ps1`.

Trên Windows, nếu tiếng Việt trong terminal bị lỗi font:

```powershell
chcp 65001
$env:PYTHONIOENCODING = "utf-8"
```

## 2. Tài khoản demo

| Email | Vai trò | Thấy gì |
|---|---|---|
| `admin@univ.edu.vn` | Quản trị | Toàn bộ sinh viên, quản lý user, nhật ký |
| `coVan01@univ.edu.vn` | Cố vấn | Chỉ sinh viên được gán cho mình |
| `giangVien01@univ.edu.vn` | Giảng viên | Chỉ sinh viên trong môn mình dạy |

Mật khẩu chung: `Demo@12345`

## 3. Sản phẩm có gì (đối chiếu yêu cầu đề)

| Yêu cầu | Đã có |
|---|---|
| Web/app hoàn chỉnh, deploy online | FastAPI + Jinja2, 1 container, sẵn `Dockerfile` + `render.yaml` |
| Đăng nhập & phân quyền cơ bản | Session cookie httpOnly, 3 vai trò, **phân quyền ở tầng SQL** |
| Quản lý user | Tạo tài khoản, khoá/mở khoá, gán vai trò |
| UI/UX hoàn chỉnh | 9 màn hình, design system riêng, responsive, tiếng Việt |
| ML dự báo rủi ro | Logistic Regression + Gradient Boosting, 3 mốc tuần, chấm điểm theo lô |
| Giải thích yếu tố rủi ro | Đóng góp từng đặc trưng (log-odds) → câu tiếng Việt cho cố vấn |
| Gợi ý hướng can thiệp | Playbook của trường + LLM diễn đạt (tuỳ chọn) |
| Theo dõi hiệu quả can thiệp | Trang so sánh nhóm can thiệp vs nhóm so sánh |
| Guardrail bảo mật, không gán nhãn | Nhật ký truy cập, ẩn danh hoá trước khi gọi LLM, không auto-gửi sinh viên |

## 4. Kiến trúc

```
Trình duyệt
    │  HTML (server-side render, Jinja2)
FastAPI  ──►  SQLite (dev) / Postgres (prod)
    │            ├── students, courses, enrollments, weekly_activity
    │            ├── risk_scores (score + band + drivers theo từng mốc tuần)
    │            ├── interventions, explanations
    │            └── audit_logs, users
    ├── ML offline: ml/train.py → artifacts/model_w{4,8,12}.joblib
    └── LLM (tuỳ chọn): OpenAI/Claude, payload đã ẩn danh, có fallback template
```

Chọn **server-side render** thay vì SPA vì: không cần Node.js, deploy 1 service duy nhất, tải nhanh, và toàn bộ logic phân quyền nằm ở server.

## 5. Dữ liệu & mô hình

**Mô phỏng có cấu trúc nhân quả**, không phải random thuần:

- Mỗi sinh viên có 2 biến ẩn: năng lực và tính kỷ luật.
- ~22% gặp "cú sốc" ở một tuần ngẫu nhiên → tương tác LMS tụt dần (model không thấy cú sốc, chỉ thấy hành vi).
- Điểm giữa kỳ, chuyên cần, nộp bài, video, forum đều sinh ra từ trạng thái ẩn đó.
- Nhóm rủi ro cao được can thiệp từ tuần 9, một phần hồi phục → tạo dữ liệu cho trang hiệu quả.

**Kết quả hiện tại** (tập kiểm thử 25%, tỉ lệ nhóm cần can thiệp 16.4%):

| Mốc | AUC (LR) | PR-AUC | Recall@K | AUC (GBM) |
|---|---|---|---|---|
| Tuần 4 | 0.803 | 0.379 | 0.41 | 0.836 |
| Tuần 8 | 0.840 | 0.448 | 0.41 | 0.807 |
| Tuần 12 | 0.852 | 0.443 | 0.41 | 0.805 |

`Recall@K` = trong K sinh viên rủi ro nhất (K = 15% năng lực cố vấn), bắt được bao nhiêu % số sinh viên thực sự rời trường. Đây là chỉ số khớp vận hành, quan trọng hơn AUC.

**Chống rò rỉ dữ liệu:**
- Mỗi mốc chỉ dùng dữ liệu có `week <= cutoff`; tuần 4 chưa có điểm giữa kỳ nên mô hình tuần 4 **không dùng** đặc trưng điểm.
- Chia train/test theo sinh viên.
- Mỗi lần chấm lưu `model_version`, `cutoff_week`, `drivers` → tái lập được.

## 6. Guardrail

- Phân quyền kiểm tra trong câu SQL (`visible_condition`), không chỉ ẩn menu.
- Audit log: đăng nhập, xem hồ sơ, tạo can thiệp, xuất CSV.
- Mật khẩu PBKDF2-SHA256; cookie phiên httpOnly, sameSite=lax.
- Gửi LLM **chỉ số liệu ẩn danh** (allow-list), không gửi tên/mã/email.
- LLM lỗi → tự động fallback template; không bao giờ để trang trắng.
- Không có nhãn "sẽ bỏ học"; không tự động gửi thông báo cho sinh viên.

## 7. Deploy

**Render (khuyến nghị, free tier):**

1. Đẩy code lên GitHub.
2. Render → New → Blueprint → chọn repo (đã có `render.yaml`).
3. Nhập `OPENAI_API_KEY` nếu dùng LLM (có thể bỏ trống).
4. `scripts/bootstrap.py` tự seed + train khi container khởi động.

**Docker:**

```bash
docker build -t early-warning .
docker run -p 8000:8000 -e SECRET_KEY=doi-ngay early-warning
```

Lưu ý: free tier dùng ổ đĩa tạm thời → dữ liệu reset mỗi lần deploy. Với dữ liệu thật, dùng Postgres (đặt `DATABASE_URL`) và bỏ bước seed.

## 8. Cấu trúc thư mục

```
app/
  main.py          # tạo app, đăng nhập/đăng xuất, exception handler
  views.py         # toàn bộ route HTML
  services.py      # truy vấn + phân quyền theo phạm vi
  models.py        # schema SQLAlchemy
  security.py      # băm mật khẩu, session, audit
  narrative.py     # playbook + giải thích tiếng Việt
  llm.py           # gọi OpenAI/Claude, guardrail, fallback
  templates/       # 9 màn hình
  static/          # CSS + JS (không dùng CDN)
ml/
  generate_data.py # sinh dữ liệu mô phỏng
  features.py      # đặc trưng point-in-time
  train.py         # huấn luyện + chấm điểm theo lô
scripts/
  seed.py          # reset DB + tạo user + gọi generator
  bootstrap.py     # seed + train nếu DB trống (dùng khi deploy)
  smoke.py         # 24 kiểm tra end-to-end
  snapshot.py      # chụp ảnh màn hình cho báo cáo
```

## 9. Ảnh giao diện

Khi server đang chạy, lệnh sau chụp lại toàn bộ màn hình vào `shots/` (dùng cho báo cáo/slide):

```bash
python scripts/snapshot.py
```

Đã có sẵn: `login.png`, `dashboard.png`, `worklist.png`, `student.png`, `interventions.png`,
`effectiveness.png`, `method.png`, `admin_users.png`, `mobile390.png` (khổ điện thoại).

## 10. Giới hạn & việc còn phải làm

- Dữ liệu mô phỏng; cần thay bằng dữ liệu thật (schema đã sẵn sàng, chỉ cần viết connector).
- Chưa kiểm định công bằng theo nhóm (giới, vùng miền) — bắt buộc trước khi dùng thật.
- Hiệu quả can thiệp mới là so sánh mô tả, chưa phải thử nghiệm đối chứng ngẫu nhiên.
- Chưa có giám sát drift tự động.

Chi tiết cách làm từng bước trên VS Code: xem [HUONG-DAN.md](HUONG-DAN.md).
