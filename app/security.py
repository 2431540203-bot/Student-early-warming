"""Xác thực, phân quyền, audit.

Chọn session cookie ký bằng itsdangerous thay vì JWT vì:
- server-rendered (Jinja2) -> không cần token trong localStorage (an toàn hơn XSS)
- logout = xoá cookie, không cần blacklist
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import SECRET_KEY, SESSION_COOKIE, SESSION_COOKIE_SECURE, SESSION_MAX_AGE
from app.db import get_db
from app.models import AuditLog, User

_serializer = URLSafeTimedSerializer(SECRET_KEY, salt="ew-session")

PBKDF2_ROUNDS = 240_000


# ------------------------------------------------------------------ password
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt, expected = stored.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(rounds))
    return hmac.compare_digest(digest.hex(), expected)


# ------------------------------------------------------------------- session
def issue_session(response, user_id: int) -> None:
    token = _serializer.dumps({"uid": user_id})
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=SESSION_COOKIE_SECURE,  # đặt COOKIE_SECURE=1 khi chạy HTTPS (Render/Railway)
        path="/",
    )


def clear_session(response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    user = db.get(User, data.get("uid"))
    if user is None or not user.is_active:
        return None
    return user


def require_user(user: User | None = Depends(current_user)) -> User:
    if user is None:
        raise HTTPException(status_code=status.HTTP_303_SEE_OTHER, headers={"Location": "/login"})
    return user


CurrentUser = Annotated[User, Depends(require_user)]


def require_role(*roles: str):
    def _dep(user: User = Depends(require_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập chức năng này.")
        return user

    return _dep


# -------------------------------------------------------------------- audit
def log_action(db: Session, user: User | None, action: str, *, target_type: str = "", target_id: str = "", detail: str = "") -> None:
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            detail=detail,
        )
    )


def get_user_by_email(db: Session, email: str) -> User | None:
    """So khớp không phân biệt hoa/thường (người dùng hay gõ coVan01 hoặc covan01)."""
    return db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
