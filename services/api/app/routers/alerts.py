from __future__ import annotations

from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.alerts import METRICS, evaluate_org
from app.db import get_db
from app.models import AlertRule, App, AuditLog, Notification, OrgSettings, TrackedApp, User, utcnow
from app.security import current_user, require_role

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    metric: str
    threshold: float = 0
    app_id: Optional[int] = None


@router.get("/metrics")
def metrics(_: User = Depends(current_user)):
    return [{"key": k, "label": v} for k, v in METRICS.items()]


@router.get("/rules")
def list_rules(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rules = db.scalars(select(AlertRule).where(AlertRule.org_id == user.org_id).order_by(AlertRule.id.desc()))
    return [{"id": r.id, "name": r.name, "metric": r.metric, "metric_label": METRICS.get(r.metric, r.metric),
             "threshold": r.threshold, "app_id": r.app_id,
             "app_name": db.get(App, r.app_id).name if r.app_id and db.get(App, r.app_id) else None,
             "active": r.active, "last_evaluated_at": r.last_evaluated_at} for r in rules]


@router.post("/rules")
def create_rule(body: RuleIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    if body.metric not in METRICS:
        raise HTTPException(422, f"Unknown metric. Choose one of: {', '.join(METRICS)}")
    if body.metric in ("rating_below",) and not (0 < body.threshold <= 5):
        raise HTTPException(422, "Rating threshold must be between 0 and 5.")
    if body.metric in ("rank_move", "ratings_growth", "keyword_move") and body.threshold < 1:
        raise HTTPException(422, "Threshold must be at least 1.")
    if body.app_id and not db.get(TrackedApp, (user.org_id, body.app_id)):
        raise HTTPException(422, "Track this app first (My Applications or Competitors).")
    r = AlertRule(org_id=user.org_id, created_by=user.id, **body.model_dump())
    db.add(r)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="alert.create", target=body.name))
    db.commit()
    return {"id": r.id}


def _own_rule(db, user, rule_id) -> AlertRule:
    r = db.get(AlertRule, rule_id)
    if not r or r.org_id != user.org_id:
        raise HTTPException(404, "Rule not found")
    return r


@router.patch("/rules/{rule_id}")
def toggle_rule(rule_id: int, active: bool, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    _own_rule(db, user, rule_id).active = active
    db.commit()
    return {"ok": True}


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    db.delete(_own_rule(db, user, rule_id))
    db.commit()
    return {"ok": True}


@router.post("/evaluate")
def evaluate_now(user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    created = evaluate_org(db, user.org_id)
    return {"created": len(created)}


@router.get("/notifications")
def notifications(unread: bool = False, page: int = Query(1, ge=1), user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.org_id == user.org_id)
    if unread:
        q = q.where(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    unread_n = db.scalar(select(func.count()).where(Notification.org_id == user.org_id, Notification.read_at.is_(None)))
    rows = db.scalars(q.order_by(Notification.created_at.desc()).offset((page - 1) * 50).limit(50))
    return {"data": [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "app_id": n.app_id,
                      "evidence": n.evidence, "created_at": n.created_at, "read": n.read_at is not None,
                      "delivered": n.delivered} for n in rows],
            "meta": {"total": total, "unread": unread_n, "page": page}}


@router.post("/notifications/read")
def mark_read(ids: Optional[list] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.org_id == user.org_id, Notification.read_at.is_(None))
    if ids:
        q = q.where(Notification.id.in_(ids))
    for n in db.scalars(q):
        n.read_at = utcnow()
    db.commit()
    return {"ok": True}


class SlackIn(BaseModel):
    webhook_url: str = Field(default="", max_length=500)


@router.get("/settings")
def get_settings_(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(OrgSettings, user.org_id)
    url = s.slack_webhook_url if s else ""
    return {"slack_configured": bool(url), "slack_hint": (url[:34] + "…") if url else ""}


@router.put("/settings")
def put_settings(body: SlackIn, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    url = body.webhook_url.strip()
    if url:
        p = urlparse(url)
        # Only Slack incoming webhooks: prevents using the server to call arbitrary/internal URLs.
        if p.scheme != "https" or p.hostname != "hooks.slack.com" or not p.path.startswith("/services/"):
            raise HTTPException(422, "Paste a Slack incoming webhook URL (https://hooks.slack.com/services/…).")
    s = db.get(OrgSettings, user.org_id) or OrgSettings(org_id=user.org_id)
    s.slack_webhook_url = url
    db.add(s)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="alerts.slack_" + ("set" if url else "cleared")))
    db.commit()
    return {"slack_configured": bool(url)}
