"""Điểm vào ứng dụng FastAPI."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Form, Request, status
from fastapi.exception_handlers import http_exception_handler as default_http_exception_handler
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import CURRENT_TERM
from app.db import get_db, init_db
from app.models import User
from app.security import clear_session, current_user, get_user_by_email, issue_session, log_action, verify_password
from app.templating import render

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Cảnh báo sớm sinh viên có nguy cơ bỏ học",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


# ------------------------------------------------------------------- auth
@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db), user: User | None = Depends(current_user)):
    if user:
        return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    return render(request, "login.html", error=None, title="Đăng nhập")


@app.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = get_user_by_email(db, email)
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        log_action(db, user, "login_failed", detail=email[:120])
        db.commit()
        return render(request, "login.html", error="Email hoặc mật khẩu không đúng.", title="Đăng nhập")

    log_action(db, user, "login", detail=f"role={user.role}")
    db.commit()
    response = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    issue_session(response, user.id)
    return response


@app.post("/logout")
def logout(request: Request, db: Session = Depends(get_db), user: User | None = Depends(current_user)):
    if user:
        log_action(db, user, "logout")
        db.commit()
    response = RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
    clear_session(response)
    return response


@app.get("/health")
def health():
    return {"status": "ok", "term": CURRENT_TERM}


# --------------------------------------------------- nạp views sau khi tạo app
from app import views  # noqa: E402

app.include_router(views.router)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler_html(request: Request, exc: StarletteHTTPException):
    """Lỗi 403/404 trả về trang HTML thay vì JSON (trừ các route /api)."""
    if request.url.path.startswith("/api") or exc.status_code < 400:
        return await default_http_exception_handler(request, exc)
    titles = {403: "Không có quyền", 404: "Không tìm thấy", 401: "Cần đăng nhập"}
    messages = {
        403: "Bạn không có quyền truy cập chức năng này.",
        404: "Trang hoặc dữ liệu bạn tìm không tồn tại, hoặc nằm ngoài phạm vi bạn được phép xem.",
        401: "Vui lòng đăng nhập để tiếp tục.",
    }
    return render(
        request, "error.html", user=None, status_code=exc.status_code,
        title=titles.get(exc.status_code, "Có lỗi"), code=exc.status_code,
        message=messages.get(exc.status_code, str(exc.detail)),
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
