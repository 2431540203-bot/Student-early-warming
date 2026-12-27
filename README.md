# Cảnh báo sớm sinh viên có nguy cơ bỏ học

Sản phẩm web cho cố vấn học tập: phát hiện sớm sinh viên có nguy cơ sa sút/bỏ học từ **tuần 4**, giải thích **vì sao**, gợi ý **can thiệp gì**, và **theo dõi hiệu quả** sau can thiệp.

> **🌐 Bản chạy trực tuyến:** https://early-warning-7s4b.onrender.com
>
> Đề bài: AI20K-004 — AI Dự Báo & Cảnh Báo Sớm Sinh Viên Có Nguy Cơ Bỏ Học.
> Dữ liệu vận hành trong repo là **dữ liệu mô phỏng** (không phải sinh viên thật); mô hình được **kiểm chứng thêm trên bộ dữ liệu thật UCI** (4.424 sinh viên).

---

## 1. Đối chiếu yêu cầu đề

| Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|
| Sản phẩm web/app hoàn chỉnh | ✅ | FastAPI + Jinja2, 10 màn hình, không phải notebook/CLI |
| Deployed online, có URL | ✅ | https://early-warning-7s4b.onrender.com (Render free, đã test live 23 mục: đăng nhập, RBAC, hồ sơ, UCI, quản trị user, CSV) |
| Đăng nhập & phân quyền cơ bản | ✅ | Session cookie httpOnly, PBKDF2-SHA256, 3 vai trò, **phân quyền ở tầng SQL** |
| Quản lý user | ✅ | Tạo, sửa họ tên/vai trò, **đặt lại mật khẩu**, khoá/mở khoá, chặn tự hạ quyền & chặn xoá admin cuối |
| Giao diện UI/UX hoàn chỉnh | ✅ | Design system v2, icon SVG inline, responsive, tiếng Việt |
| ML dự báo rủi ro | ✅ | Logistic Regression + Gradient Boosting, 3 mốc tuần, chấm điểm theo lô |
| LLM (OpenAI/Claude) | ✅ code sẵn sàng | Hỗ trợ **OpenAI, Anthropic Claude và Google Gemini** (Gemini có gói miễn phí); chỉ cần đặt API key, không có thì tự dùng mẫu cố định |
| Giải thích yếu tố rủi ro | ✅ | Đóng góp từng đặc trưng (log-odds) → câu tiếng Việt |
| Gợi ý hướng can thiệp | ✅ | Playbook của trường (cố vấn, học tập, tài chính, kế hoạch) + LLM diễn đạt |
| Theo dõi hiệu quả can thiệp | ✅ | So sánh nhóm can thiệp vs nhóm so sánh, có cảnh báo nhân quả |
| Guardrail bảo mật, không gán nhãn | ✅ | Audit log, ẩn danh trước khi gọi LLM, không auto-gửi sinh viên, luôn "có nguy cơ" |

## 2. Chạy trong 3 phút

```bash
python scripts/seed.py      # 420 sinh viên + 1 học kỳ 16 tuần + 9 tài khoản demo
python -m ml.train          # huấn luyện 3 mô hình (tuần 4/8/12) + chấm điểm
python -m uvicorn app.main:app --reload --port 8000
```

Mở http://127.0.0.1:8000 — hoặc nhấn đúp `run.ps1`.

Tests (không cần server):

```bash
pip install -r requirements-dev.txt
python -m pytest -q          # 14 test: auth, RBAC, nghiệp vụ, quản trị user
```

Kiểm tra end-to-end khi server đang chạy: `python scripts/smoke.py` (24 kiểm tra).

Trên Windows, nếu tiếng Việt trong terminal bị lỗi font:

```powershell
chcp 65001
$env:PYTHONIOENCODING = "utf-8"
```

> Máy có nhiều bản Python: dùng đúng interpreter đã cài `requirements.txt` (kiểm tra bằng `python -c "import fastapi, uvicorn"`).

## 3. Tài khoản demo

| Email | Vai trò | Thấy gì |
|---|---|---|
| `admin@univ.edu.vn` | Quản trị | Toàn bộ sinh viên, quản lý user, nhật ký |
| `coVan01@univ.edu.vn` | Cố vấn | Chỉ sinh viên được gán cho mình |
| `giangVien01@univ.edu.vn` | Giảng viên | Chỉ sinh viên trong môn mình dạy |

Mật khẩu chung: `Demo@12345`

## 4. Màn hình chính

1. **Đăng nhập** — hero gradient, khối tài khoản demo.
2. **Tổng quan** — 4 KPI, donut phân bố rủi ro, xu hướng theo tuần, bảng ưu tiên.
3. **Danh sách rủi ro** — lọc theo mức/ngành/tên, phân trang, xuất CSV.
4. **Hồ sơ sinh viên** — ring gauge điểm rủi ro, yếu tố đóng góp, điểm tích cực, giải thích cho cố vấn, gợi ý can thiệp, timeline can thiệp, chỉ số học kỳ, heatmap LMS, bảng môn.
5. **Can thiệp** — ghi nhận và đổi trạng thái.
6. **Hiệu quả** — so sánh 2 nhóm, chênh lệch, cảnh báo nhân quả.
7. **Phương pháp & giới hạn** — metrics theo tuần, **kiểm chứng UCI thật**, đặc trưng quan trọng, guardrail, giới hạn.
8. **Người dùng** — danh sách, tạo, sửa vai trò, đặt lại mật khẩu, khoá/mở khoá.
9. **Sửa tài khoản** — form chi tiết + thống kê liên quan.
10. **Nhật ký truy cập** — audit log 200 hoạt động gần nhất.

## 5. Kiến trúc

```
Trình duyệt
    │  HTML (server-side render, Jinja2)
FastAPI  ──►  SQLite (dev) / Postgres (prod)
    │            ├── students, courses, enrollments, weekly_activity
    │            ├── risk_scores (score + band + drivers theo từng mốc tuần)
    │            ├── interventions, explanations
    │            └── audit_logs, users
    ├── ML offline: ml/train.py → artifacts/model_w{4,8,12}.joblib
    └── LLM (tuỳ chọn): OpenAI hoặc Anthropic Claude, payload ẩn danh, fallback template
```

Chọn **server-side render** thay vì SPA vì: không cần Node.js, deploy 1 service duy nhất, tải nhanh, và toàn bộ logic phân quyền nằm ở server.

## 6. Dữ liệu & mô hình

**Mô phỏng có cấu trúc nhân quả** (để minh hoạ luồng vận hành có log LMS theo tuần + can thiệp):

- Mỗi sinh viên có 2 biến ẩn: năng lực và tính kỷ luật.
- ~22% gặp "cú sốc" ở một tuần ngẫu nhiên → tương tác LMS tụt dần.
- Điểm giữa kỳ, chuyên cần, nộp bài, video, forum đều sinh ra từ trạng thái ẩn đó.
- Nhóm rủi ro cao được can thiệp từ tuần 9, một phần hồi phục → dữ liệu cho trang hiệu quả.

**Kết quả trên dữ liệu mô phỏng** (tập kiểm thử 25%, tỉ lệ nhóm cần can thiệp 16.4%):

| Mốc | AUC (LR) | PR-AUC | Recall@K | AUC (GBM) |
|---|---|---|---|---|
| Tuần 4 | 0.803 | 0.379 | 0.41 | 0.836 |
| Tuần 8 | 0.840 | 0.448 | 0.41 | 0.807 |
| Tuần 12 | 0.852 | 0.443 | 0.41 | 0.805 |

`Recall@K` = trong K sinh viên rủi ro nhất (K = 15% năng lực cố vấn), bắt được bao nhiêu % số sinh viên thực sự rời trường.

**Kiểm chứng trên dữ liệu thật UCI** (4.424 sinh viên, 37 cột; chỉ dùng dữ liệu học kỳ 1):

| Chỉ số | Giá trị |
|---|---|
| AUC | **0.895** |
| PR-AUC | 0.845 |
| Brier | 0.109 |
| Năng lực phát hiện | K=200 → bắt 195/…, recall 0.14, precision 0.97, lift 3.0× |

Bộ UCI **không có log LMS theo tuần và không có dữ liệu can thiệp**, nên dùng để kiểm chứng mô hình chứ không thay thế giao diện demo. Chạy lại: `python -m ml.benchmark_uci`.

**Chống rò rỉ dữ liệu:**
- Mỗi mốc chỉ dùng dữ liệu có `week <= cutoff`; tuần 4 chưa có điểm giữa kỳ nên mô hình tuần 4 **không dùng** đặc trưng điểm.
- Chia train/test theo sinh viên.
- Mỗi lần chấm lưu `model_version`, `cutoff_week`, `drivers` → tái lập được.

## 7. Bật LLM (OpenAI, Claude hoặc Gemini)

Chỉ cần đặt **một** key; app tự đọc `.env` (đã có `python-dotenv`):

```powershell
# OpenAI
$env:OPENAI_API_KEY = "sk-..."
$env:OPENAI_MODEL  = "gpt-4o-mini"

# hoặc Anthropic Claude
$env:ANTHROPIC_API_KEY = "sk-ant-..."
$env:ANTHROPIC_MODEL   = "claude-3-5-haiku-latest"

# hoặc Google Gemini (miễn phí, lấy key tại https://aistudio.google.com/apikey)
$env:GEMINI_API_KEY = "AIza..."
$env:GEMINI_MODEL   = "gemini-2.5-flash"

python -m uvicorn app.main:app --reload --port 8000
```

Hoặc copy `.env.example` thành `.env` rồi điền. Sau đó vào hồ sơ sinh viên → thẻ **"Giải thích cho cố vấn"** có nút **"Tạo lại bằng AI"**.

- Chỉ gửi số liệu đã ẩn danh (allow-list), không gửi tên/mã/email.
- Prompt cấm khẳng định "sẽ bỏ học", cấm lời khuyên y tế/pháp lý.
- Lỗi mạng / hết quota → tự fallback về mẫu giải thích cố định, không bao giờ trang trắng.
- Trang Phương pháp hiển thị provider đang dùng (`OpenAI`, `Anthropic Claude` hoặc "chưa cấu hình").

## 8. Guardrail

- Phân quyền kiểm tra trong câu SQL (`visible_condition`), không chỉ ẩn menu.
- Audit log: đăng nhập, xem hồ sơ, tạo/sửa can thiệp, quản trị user, xuất CSV.
- Mật khẩu PBKDF2-SHA256; cookie phiên httpOnly, sameSite=lax, `COOKIE_SECURE=1` khi HTTPS.
- Gửi LLM **chỉ số liệu ẩn danh**, không bao giờ gửi tên/mã/email.
- Không có nhãn "sẽ bỏ học"; không tự động gửi thông báo cho sinh viên.

## 9. Deploy lấy URL

**Render (khuyến nghị, free tier):**

1. Đẩy code lên GitHub (repo đã có sẵn: `Student-early-warming`).
2. Render → New → **Blueprint** → chọn repo (đã có `render.yaml`).
3. Trong Environment: nhập `OPENAI_API_KEY` **hoặc** `ANTHROPIC_API_KEY` **hoặc** `GEMINI_API_KEY` (có thể bỏ trống cả ba).
   `SECRET_KEY` được tự sinh; `COOKIE_SECURE=1` đã cấu hình sẵn trong blueprint.
4. `scripts/bootstrap.py` tự seed + train khi container khởi động (đã kiểm tra trên DB trống).
5. Lấy URL dạng `https://<tên>.onrender.com` → dán vào README và nộp.

**Docker:**

```bash
docker build -t early-warning .
docker run -p 8000:8000 -e SECRET_KEY=doi-ngay early-warning
```

Lưu ý: free tier dùng ổ đĩa tạm thời → dữ liệu reset mỗi lần deploy (bootstrap tạo lại). Với dữ liệu thật, dùng Postgres (đặt `DATABASE_URL`) và bỏ bước seed. Free tier "ngủ" sau 15 phút → lần mở đầu chậm ~30 giây.

## 10. Cấu trúc thư mục

```
app/
  main.py            # tạo app, đăng nhập/đăng xuất, exception handler
  views.py           # toàn bộ route HTML (gồm quản trị user)
  services.py        # truy vấn + phân quyền theo phạm vi
  models.py          # schema SQLAlchemy
  security.py        # băm mật khẩu, session, audit
  narrative.py       # playbook + giải thích tiếng Việt
  llm.py             # OpenAI / Anthropic, guardrail, fallback
  config.py          # đọc .env, chọn provider LLM
  templates/         # 11 template + _icons.html (SVG inline)
  static/            # CSS design system v2 + JS (không dùng CDN)
ml/
  generate_data.py   # sinh dữ liệu mô phỏng
  features.py        # đặc trưng point-in-time
  train.py           # huấn luyện + chấm điểm theo lô
  benchmark_uci.py   # kiểm chứng trên dữ liệu thật UCI
tests/               # pytest (14 test)
scripts/
  seed.py            # reset DB + tạo user + gọi generator
  bootstrap.py       # seed + train nếu DB trống (dùng khi deploy)
  smoke.py           # 24 kiểm tra end-to-end
  snapshot.py        # chụp ảnh màn hình cho báo cáo
artifacts/           # model_*.joblib, metrics.json, uci_benchmark.json
```

## 11. Ảnh giao diện

Khi server đang chạy, lệnh sau chụp lại toàn bộ màn hình vào `shots/`:

```bash
python scripts/snapshot.py
```

Đã có sẵn: `login.png`, `dashboard.png`, `worklist.png`, `student.png`, `interventions.png`,
`effectiveness.png`, `method.png`, `admin_users.png`, `admin_user_edit.png`, `mobile390.png` (khổ điện thoại).

## 12. Giới hạn & bước tiếp theo

- Dữ liệu vận hành là mô phỏng; cần nối dữ liệu thật của trường (schema đã sẵn sàng).
- Chưa kiểm định công bằng theo nhóm (giới, vùng miền) — bắt buộc trước khi dùng thật.
- Hiệu quả can thiệp mới là so sánh mô tả, chưa phải thử nghiệm đối chứng ngẫu nhiên.
- Chưa có giám sát drift tự động.

Chi tiết cách làm từng bước trên VS Code: xem [HUONG-DAN.md](HUONG-DAN.md).
