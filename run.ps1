# Chạy nhanh toàn bộ app trên Windows (UTF-8 cho tiếng Việt)
$ErrorActionPreference = "Stop"

chcp 65001 > $null
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

Write-Host "Dang chay web tai http://127.0.0.1:8000 ..." -ForegroundColor Cyan
python -m uvicorn app.main:app --reload --port 8000
