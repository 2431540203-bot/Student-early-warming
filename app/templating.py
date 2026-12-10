"""Helper render template dùng chung."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.config import BAND_LABEL, CURRENT_TERM, INTERVENTION_KINDS, INTERVENTION_STATUS, MODEL_VERSION

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

templates = Jinja2Templates(directory=str(TEMPLATE_DIR))


def _pct(value) -> str:
    try:
        return f"{float(value) * 100:.0f}%"
    except (TypeError, ValueError):
        return "—"


def _vnd(value) -> str:
    try:
        return f"{float(value) / 1_000_000:.1f} tr"
    except (TypeError, ValueError):
        return "—"


def _date(value, fmt: str = "%d/%m/%Y %H:%M") -> str:
    if isinstance(value, dt.datetime):
        return value.strftime(fmt)
    return "—"


templates.env.filters["pct"] = _pct
templates.env.filters["vnd"] = _vnd
templates.env.filters["date"] = _date
templates.env.globals.update(
    BAND_LABEL=BAND_LABEL,
    INTERVENTION_KINDS=INTERVENTION_KINDS,
    INTERVENTION_STATUS=INTERVENTION_STATUS,
    CURRENT_TERM=CURRENT_TERM,
    MODEL_VERSION=MODEL_VERSION,
)


def render(request: Request, name: str, *, user=None, active: str = "", status_code: int = 200, **ctx):
    context = {"request": request, "user": user, "active": active, "title": ctx.pop("title", "")}
    context.update(ctx)
    return templates.TemplateResponse(request=request, name=name, context=context, status_code=status_code)
