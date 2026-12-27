# Hướng dẫn làm trên VS Code — từng bước

Project nằm ở:

```
C:\Users\NAMGIANG\OneDrive\Tài liệu\deepseek-harness\default-workspace\student-early-warning
```

---

## Bước 0 — Mở project trong VS Code

Mở VS Code → **File → Open Folder** → chọn thư mục `student-early-warning`.

Hoặc trong terminal:

```powershell
cd "C:\Users\NAMGIANG\OneDrive\Tài liệu\deepseek-harness\default-workspace\student-early-warning"
code .
```

Khi mở đúng, sidebar trái sẽ thấy các thư mục `app/`, `ml/`, `scripts/`, `.vscode/`.

---

## Bước 1 — Cài extension (làm 1 lần)

VS Code sẽ hỏi "Do you want to install the recommended extensions?" → bấm **Install**.

Nếu không thấy hỏi, mở **Extensions** (`Ctrl+Shift+X`) và cài:

- **Python** (Microsoft) — bắt buộc
- **Python Debugger** (Microsoft) — bắt buộc
- **Jinja** (samuelcolvin) — để syntax highlight template

---

## Bước 2 — Kiểm tra Python

Mở terminal trong VS Code (`` Ctrl+` ``), chạy:

```powershell
python --version
python -c "import fastapi, sklearn, pandas; print('OK')"
```

Máy bạn đã có Python 3.12 và đủ thư viện → phải in ra `Python 3.12.10` và `OK`.

> **Chọn interpreter:** `Ctrl+Shift+P` → gõ `Python: Select Interpreter` → chọn `Python 3.12.x` (đường dẫn `C:\Users\NAMGIANG\AppData\Local\Programs\Python\Python312\python.exe`).

### (Tuỳ chọn nhưng nên làm) tạo môi trường ảo

Chỉ cần khi bạn muốn cô lập thư viện hoặc deploy:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Nếu PowerShell chặn script, chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` rồi thử lại.

---

## Bước 3 — Tạo dữ liệu

Trong terminal VS Code:

```powershell
python scripts/seed.py
```

Kết quả mong đợi:

```
SEED XONG
  Sinh viên         : 420
  Môn học           : 14
  Can thiệp mô phỏng: 47
  Tỉ lệ bỏ học      : 17.9%
```

Nếu tiếng Việt bị lỗi font, chạy trước:

```powershell
chcp 65001
$env:PYTHONIOENCODING = "utf-8"
```

---

## Bước 4 — Huấn luyện mô hình

```powershell
python -m ml.train
```

Kết quả mong đợi (3 dòng cho mỗi mô hình):

```
[w 8] LR  auc=0.840 pr=0.448 recall@16=0.41
[w 8] GB  auc=0.807 pr=0.407 recall@16=0.41
```

Lệnh này tạo ra:
- `artifacts/model_w4.joblib`, `model_w8.joblib`, `model_w12.joblib`
- `artifacts/metrics.json` — trang **Phương pháp & giới hạn** đọc file này
- Điểm rủi ro cho cả 420 sinh viên ở 3 mốc tuần (bảng `risk_scores`)

> Mỗi lần đổi công thức đặc trưng, chạy lại lệnh này. Không cần chạy lại `seed.py` trừ khi muốn tạo dữ liệu mới.

---

## Bước 5 — Chạy web

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

Hoặc nhấn **F5** và chọn `▶ Web (uvicorn, reload)`.

Mở trình duyệt: **http://127.0.0.1:8000**

Đăng nhập `admin@univ.edu.vn` / `Demo@12345`.

> `--reload` nghĩa là sửa file `.py` hay `.html` xong chỉ cần **F5 trình duyệt**, không phải khởi động lại server.

---

## Bước 6 — Bấm thử để hiểu sản phẩm (5 phút)

Làm đúng thứ tự này, bạn sẽ hiểu toàn bộ luồng nghiệp vụ:

1. **Tổng quan** — xem 4 ô số liệu, đổi mốc `Tuần 4 / 8 / 12` ở góc phải.
2. **Danh sách rủi ro** — lọc `Nguy cơ cao`, tìm một tên, bấm **Xem hồ sơ**.
3. **Hồ sơ sinh viên**:
   - đọc phần **"Vì sao bị xếp vào nhóm này"** (các thanh đỏ = yếu tố đóng góp),
   - đọc **"Giải thích cho cố vấn"**,
   - đọc **"Gợi ý can thiệp"**,
   - kéo xuống **Ghi nhận can thiệp** → chọn hình thức → Lưu.
4. **Can thiệp** — đổi trạng thái một can thiệp sang "Đã hoàn tất".
5. **Hiệu quả** — xem chênh lệch giữa nhóm can thiệp và nhóm so sánh.
6. **Phương pháp & giới hạn** — bảng AUC / Recall@K, mục **Kiểm chứng trên dữ liệu thật (UCI)**, danh sách guardrail.
7. **Người dùng** (chỉ admin) — bấm **Sửa** một tài khoản, đổi vai trò / đặt lại mật khẩu / khoá-mở → Lưu. Hệ thống chặn tự hạ quyền và chặn xoá quản trị viên cuối cùng.
8. Đăng xuất, đăng nhập `coVan01@univ.edu.vn` → mở `/admin/users` → bị chặn 403. Thử mở hồ sơ của sinh viên không thuộc quyền mình → 404. **Đây là bằng chứng phân quyền chạy thật, không chỉ ẩn nút.**

---

## Bước 7 — Vòng lặp sửa code (bản đồ file)

| Muốn đổi gì | Sửa file |
|---|---|
| Chữ, layout một màn hình | `app/templates/*.html` |
| Màu sắc, khoảng cách | `app/static/app.css` (đầu file có biến `--brand`, `--high`…) |
| Thêm/sửa trang, route | `app/views.py` |
| Câu truy vấn, phân quyền | `app/services.py` (`visible_condition` là chỗ quan trọng nhất) |
| Gợi ý can thiệp, câu giải thích | `app/narrative.py` (dict `PLAYBOOK`) |
| Thêm cột dữ liệu | `app/models.py` → xoá `db/` → chạy lại bước 3, 4 |
| Thêm đặc trưng cho model | `ml/features.py` (`FEATURES`) rồi chạy lại bước 4 |
| Đổi tham số mô hình | `ml/train.py` (`make_pipeline`, `C`, `n_estimators`) |
| Ngưỡng rủi ro cao/trung bình | `app/config.py` (`RISK_HIGH`, `RISK_MEDIUM`) |
| Kiểm chứng dữ liệu thật UCI | `ml/benchmark_uci.py` → `artifacts/uci_benchmark.json` |
| Bật/dùng provider AI | `app/config.py` (OpenAI / Anthropic) + `app/llm.py` |
| Test tự động | `tests/` (`pytest.ini`) |

**Chạy test tự động:**

```powershell
python -m pytest -q          # 14 test: auth, RBAC, nghiệp vụ, quản trị user
python scripts/smoke.py      # 24 kiểm tra end-to-end (cần server đang chạy)
```

**Quy trình an toàn:** sửa → lưu → F5 trình duyệt → nếu lỗi, xem terminal (traceback có tên file và số dòng).

---

## Bước 8 — Bật AI thật (tuỳ chọn)

Mặc định app dùng **mẫu giải thích cố định** — chạy được 100% offline.

App hỗ trợ **OpenAI, Anthropic Claude và Google Gemini**; chỉ cần đặt **một** key. App tự đọc file `.env` (đã có `python-dotenv` trong requirements), hoặc set biến môi trường trong terminal:

```powershell
# OpenAI
$env:OPENAI_API_KEY = "sk-..."
$env:OPENAI_MODEL  = "gpt-4o-mini"

# hoặc Claude
$env:ANTHROPIC_API_KEY = "sk-ant-..."
$env:ANTHROPIC_MODEL   = "claude-3-5-haiku-latest"

# hoặc Google Gemini (miễn phí: https://aistudio.google.com/apikey)
$env:GEMINI_API_KEY = "AIza..."
$env:GEMINI_MODEL   = "gemini-2.5-flash"
```

Hoặc tạo file `.env` (copy từ `.env.example`) rồi điền key.

Sau đó khởi động lại server. Vào hồ sơ sinh viên → nút **"Tạo lại bằng AI"** sẽ xuất hiện; trang Phương pháp hiển thị provider đang dùng.

Nếu API lỗi, app tự quay về mẫu cố định và hiện cảnh báo vàng — demo không bao giờ chết.

**An toàn:** `app/llm.py` chỉ gửi số liệu đã ẩn danh (allow-list), không gửi tên/mã/email. Đọc hàm `_payload()` để kiểm chứng.

---

## Bước 9 — Trước khi nộp: ảnh chụp + kịch bản demo

**Chụp ảnh giao diện** (server phải đang chạy):

```powershell
python scripts/snapshot.py
```

Ảnh lưu vào `shots/` — dùng cho báo cáo/slide.

**Kịch bản demo 8 phút** (tập 2 lần trước khi thi):

| Phút | Nói gì | Bấm gì |
|---|---|---|
| 0:00–1:00 | Vấn đề: nhà trường phát hiện quá muộn | Slide |
| 1:00–2:00 | Đăng nhập cố vấn, xem tổng quan | `/` |
| 2:00–3:30 | Mở 1 sinh viên nguy cơ cao, đọc yếu tố rủi ro | `/students/{id}` |
| 3:30–4:30 | Giải thích AI + gợi ý can thiệp, ghi nhận can thiệp | nút "Ghi nhận can thiệp" |
| 4:30–5:30 | Đổi mốc tuần 4 → thấy cảnh báo sớm hơn | tab Tuần 4 |
| 5:30–6:30 | Trang hiệu quả: so sánh 2 nhóm + nói rõ giới hạn nhân quả | `/effectiveness` |
| 6:30–7:30 | Guardrail: thử truy cập trái quyền → bị chặn; nhật ký | `/admin/audit` |
| 7:30–8:00 | Hạn chế + bước tiếp theo | `/method` |

Câu chốt nên nhớ: *"Chúng tôi không dự đoán ai sẽ bỏ học. Chúng tôi giúp cố vấn biết nên gặp ai trước, vì sao, và làm gì — rồi đo lại xem có hiệu quả không."*

---

## Bước 10 — Deploy lấy URL

Cần tài khoản GitHub (chưa có Git trên máy thì tải Git for Windows, hoặc upload code lên GitHub bằng web).

```powershell
git init
git add .
git commit -m "Early warning system"
git branch -M main
git remote add origin https://github.com/<tên-bạn>/early-warning.git
git push -u origin main
```

Sau đó: **render.com** → New → **Blueprint** → chọn repo → Render đọc `render.yaml` → Deploy.

- Nhập `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` hoặc `GEMINI_API_KEY` (có thể để trống cả ba). `SECRET_KEY` tự sinh, `COOKIE_SECURE=1` đã có trong blueprint.
- Lần đầu khởi động sẽ tự chạy seed + train (~30–60 giây), sau đó mở URL là dùng được.
- Free tier sẽ "ngủ" sau 15 phút không truy cập → lần mở đầu chậm ~30 giây. Nói trước với giám khảo, hoặc mở link trước 5 phút.

---

## Lỗi thường gặp

| Lỗi | Nguyên nhân | Cách sửa |
|---|---|---|
| `ModuleNotFoundError: No module named 'app'` | Chạy sai thư mục | `cd` vào `student-early-warning` rồi chạy lại |
| `UnicodeEncodeError: 'charmap'` | Terminal không phải UTF-8 | `chcp 65001` và `$env:PYTHONIOENCODING="utf-8"` |
| `no such table: users` | Chưa seed | `python scripts/seed.py` |
| Dashboard hiện "Chưa có điểm rủi ro" | Chưa train | `python -m ml.train` |
| `Address already in use` | Port 8000 đang bận | Đổi `--port 8001` hoặc tắt tiến trình cũ |
| `database is locked` | Có 2 tiến trình cùng ghi SQLite | Tắt các server cũ, chạy lại |
| Đăng nhập sai dù đúng mật khẩu | Gõ email có dấu cách | Copy đúng `coVan01@univ.edu.vn` |
| CSS không cập nhật | Trình duyệt cache | `Ctrl+F5` |
| Đổi schema mà lỗi cột | SQLite chưa có cột mới | Xoá thư mục `db/` rồi seed lại |

---

## Việc nên làm tiếp (theo thứ tự ưu tiên)

Đây là phần biến "demo chạy được" thành "sản phẩm ăn điểm":

1. **Gán cố vấn cho sinh viên trong Admin** — hiện đã có sẵn dữ liệu, nhưng chưa có màn hình gán. Thêm vào `app/views.py` + `admin_users.html`.
2. **Trang "Sinh viên của tôi"** cho cố vấn — lọc theo `advisor_id`, đặt làm trang mặc định sau đăng nhập.
3. **Email/Zalo nhắc việc** — chỉ gửi cho cố vấn (không gửi sinh viên), dùng `smtplib` hoặc webhook.
4. **Kiểm định công bằng** — báo cáo AUC theo giới/ngành trong `ml/train.py`, hiển thị ở trang phương pháp. Đây là điểm cộng lớn về guardrail.
5. **Thử nghiệm đối chứng** — chia ngẫu nhiên nhóm can thiệp, so sánh với nhóm đối chứng; đây là cách duy nhất để nói "can thiệp hiệu quả" một cách khoa học.
6. **Test tự động** — chuyển `scripts/smoke.py` sang pytest + `TestClient` để chạy trong CI.
7. **Nối dữ liệu thật** — viết `scripts/import_csv.py` đọc file điểm/LMS của trường, map vào schema có sẵn.

Mỗi mục trên đều là một "lát cắt" nhỏ, làm xong mục nào thì demo mục đó.
