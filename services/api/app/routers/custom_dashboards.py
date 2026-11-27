"""Custom dashboards: org-scoped widget layouts. Widgets render existing real-data endpoints in the browser;
the server validates every widget's type and config so saved dashboards can't hold arbitrary data."""
from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import App, AuditLog, CustomDashboard, User, utcnow
from app.security import current_user, require_role

router = APIRouter(prefix="/api/custom-dashboards", tags=["custom-dashboards"])

STORES = {"google_play", "ios"}
CC = re.compile(r"^[a-z]{2}$")
# type -> {config key: validator}
WIDGETS: Dict[str, Dict[str, Any]] = {
    "summary_kpis": {},
    "tracked_apps": {"kind": lambda v: v in ("all", "own", "competitor")},
    "app_installs": {"app_id": "app"},
    "app_metric": {"app_id": "app", "metric": lambda v: v in ("rating_count", "max_installs", "min_installs", "rating"),
                   "days": lambda v: isinstance(v, int) and 7 <= v <= 365},
    "compare_installs": {"app_ids": "apps"},
    "top_chart": {"store": lambda v: v in STORES, "country": lambda v: bool(CC.match(str(v))),
                  "category_id": lambda v: isinstance(v, str) and 0 < len(v) <= 40,
                  "chart": lambda v: v in ("free", "paid", "grossing"), "limit": lambda v: isinstance(v, int) and 1 <= v <= 50},
    "genre_share": {"store": lambda v: v in STORES, "country": lambda v: bool(CC.match(str(v))),
                    "chart": lambda v: v in ("free", "paid", "grossing")},
    "breakouts": {"store": lambda v: v in STORES, "country": lambda v: bool(CC.match(str(v)))},
    "keywords": {},
    "alerts": {},
    "revenue": {"app_id": "app"},
}
MAX_WIDGETS = 24


class WidgetIn(BaseModel):
    id: Optional[str] = None
    type: str
    title: str = Field(default="", max_length=120)
    width: int = Field(default=1, ge=1, le=3)
    config: Dict[str, Any] = {}


class DashboardIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    shared: bool = True
    widgets: List[WidgetIn] = []


def _validate(db: Session, widgets: List[WidgetIn]) -> List[dict]:
    if len(widgets) > MAX_WIDGETS:
        raise HTTPException(422, f"At most {MAX_WIDGETS} widgets per dashboard.")
    out = []
    for i, w in enumerate(widgets, 1):
        spec = WIDGETS.get(w.type)
        if spec is None:
            raise HTTPException(422, f"Widget {i}: unknown type '{w.type}'. Allowed: {', '.join(WIDGETS)}")
        cfg = {}
        for key, check in spec.items():
            if key not in w.config:
                continue
            v = w.config[key]
            if check == "app":
                if not isinstance(v, int) or not db.get(App, v):
                    raise HTTPException(422, f"Widget {i}: app {v} not found. Search and open the app first.")
            elif check == "apps":
                if not isinstance(v, list) or not 1 <= len(v) <= 6 or not all(isinstance(x, int) and db.get(App, x) for x in v):
                    raise HTTPException(422, f"Widget {i}: choose 1–6 existing apps.")
            elif not check(v):
                raise HTTPException(422, f"Widget {i}: invalid value for '{key}'.")
            cfg[key] = v
        required = {"app_installs": "app_id", "app_metric": "app_id", "revenue": "app_id", "compare_installs": "app_ids"}.get(w.type)
        if required and required not in cfg:
            raise HTTPException(422, f"Widget {i}: '{required}' is required.")
        out.append({"id": w.id or uuid.uuid4().hex[:10], "type": w.type, "title": w.title.strip(), "width": w.width, "config": cfg})
    return out


def _out(d: CustomDashboard, user: User) -> dict:
    return {"id": d.id, "name": d.name, "shared": d.shared, "widgets": d.widgets, "owner_id": d.owner_id,
            "can_edit": d.owner_id == user.id or user.role in ("admin", "owner"),
            "created_at": d.created_at, "updated_at": d.updated_at}


def _get(db: Session, user: User, dash_id: int, edit: bool = False) -> CustomDashboard:
    d = db.get(CustomDashboard, dash_id)
    if not d or d.org_id != user.org_id or (not d.shared and d.owner_id != user.id):
        raise HTTPException(404, "Dashboard not found")
    if edit and not (d.owner_id == user.id or user.role in ("admin", "owner")):
        raise HTTPException(403, "Only the owner or an admin can edit this dashboard")
    return d


@router.get("/widget-types")
def widget_types(_: User = Depends(current_user)):
    return [{"type": t, "config_keys": list(spec)} for t, spec in WIDGETS.items()]


@router.get("")
def list_dashboards(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(CustomDashboard).where(CustomDashboard.org_id == user.org_id,
                      or_(CustomDashboard.shared.is_(True), CustomDashboard.owner_id == user.id))
                      .order_by(CustomDashboard.updated_at.desc()))
    return [{**_out(d, user), "widget_count": len(d.widgets or [])} for d in rows]


@router.post("")
def create(body: DashboardIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    d = CustomDashboard(org_id=user.org_id, owner_id=user.id, name=body.name.strip(), shared=body.shared,
                        widgets=_validate(db, body.widgets))
    db.add(d)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="dashboard.create", target=d.name))
    db.commit()
    return _out(d, user)


@router.get("/{dash_id}")
def get(dash_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(_get(db, user, dash_id), user)


@router.put("/{dash_id}")
def update(dash_id: int, body: DashboardIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    d = _get(db, user, dash_id, edit=True)
    d.name, d.shared, d.widgets, d.updated_at = body.name.strip(), body.shared, _validate(db, body.widgets), utcnow()
    db.commit()
    return _out(d, user)


@router.post("/{dash_id}/duplicate")
def duplicate(dash_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    src = _get(db, user, dash_id)
    d = CustomDashboard(org_id=user.org_id, owner_id=user.id, name=f"{src.name} (copy)", shared=False,
                        widgets=[{**w, "id": uuid.uuid4().hex[:10]} for w in src.widgets or []])
    db.add(d)
    db.commit()
    return _out(d, user)


@router.delete("/{dash_id}")
def delete(dash_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    d = _get(db, user, dash_id, edit=True)
    db.delete(d)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="dashboard.delete", target=d.name))
    db.commit()
    return {"ok": True}
