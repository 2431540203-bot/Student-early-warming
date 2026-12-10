FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Render/Railway cấp biến PORT; mặc định 8000 khi chạy local
ENV PORT=8000
EXPOSE 8000

# Seed + train nếu DB trống, rồi chạy web
CMD python scripts/bootstrap.py && uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
