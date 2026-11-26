"""Alert rules evaluated on observed data after each refresh. In-app notifications + optional Slack webhook.

Rule metrics (all observed, never estimated):
  rank_move           |best-rank change| over 7 days >= threshold (any tracked chart)
  rating_below        current store rating < threshold
  new_version         a new version string was observed
  installs_bracket_up Google Play public install bracket increased
  ratings_growth      ratings gained over 7 days >= threshold
  keyword_move        observed keyword position for one of my apps moved >= threshold places
"""
from __future__ import annotations

import datetime as dt
import logging
from typing import List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import tracking
from app.models import (AlertRule, App, AppSnapshot, KeywordRank, Notification, OrgSettings, TrackedApp,
                        TrackedKeyword, utcnow)

log = logging.getLogger("eshvyn.alerts")

METRICS = {
    "rank_move": "Chart rank moved by at least N places (7 days)",
    "rating_below": "Store rating dropped below N",
    "new_version": "New version released",
    "installs_bracket_up": "Google Play install bracket increased",
    "ratings_growth": "Gained at least N ratings in 7 days",
    "keyword_move": "Tracked keyword position moved by at least N places",
}


def _notify(db: Session, org_id: int, rule: Optional[AlertRule], app: Optional[App], kind: str, title: str,
            body: str, evidence: dict, dedupe: str) -> Optional[Notification]:
    if db.scalar(select(Notification.id).where(Notification.org_id == org_id, Notification.dedupe_key == dedupe)):
        return None
    n = Notification(org_id=org_id, rule_id=rule.id if rule else None, app_id=app.id if app else None, kind=kind,
                     title=title, body=body, evidence=evidence, dedupe_key=dedupe[:200], delivered={"in_app": True})
    db.add(n)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    return n


def _snaps(db: Session, app_id: int, days: int = 10) -> List[AppSnapshot]:
    since = dt.date.today() - dt.timedelta(days=days)
    return list(db.scalars(select(AppSnapshot).where(AppSnapshot.app_id == app_id, AppSnapshot.captured_on >= since)
                           .order_by(AppSnapshot.captured_on)))


def evaluate_org(db: Session, org_id: int) -> List[Notification]:
    rules = list(db.scalars(select(AlertRule).where(AlertRule.org_id == org_id, AlertRule.active.is_(True))))
    if not rules:
        return []
    tracked = {t.app_id: t for t in db.scalars(select(TrackedApp).where(TrackedApp.org_id == org_id))}
    apps = {a.id: a for a in db.scalars(select(App).where(App.id.in_(list(tracked))))}
    moves = tracking.rank_moves(db, list(apps))
    created: List[Notification] = []
    today = dt.date.today().isoformat()
    for rule in rules:
        targets = [rule.app_id] if rule.app_id else list(apps)
        if rule.metric == "keyword_move":
            created += _keyword_rule(db, org_id, rule, set(t for t, x in tracked.items() if x.kind == "own"))
            rule.last_evaluated_at = utcnow()
            continue
        for app_id in targets:
            a = apps.get(app_id) or db.get(App, app_id)
            if not a:
                continue
            snaps = _snaps(db, a.id)
            last = snaps[-1] if snaps else None
            n = None
            if rule.metric == "rating_below" and a.rating is not None and a.rating < rule.threshold:
                n = _notify(db, org_id, rule, a, rule.metric, f"{a.name}: rating {a.rating:.2f} is below {rule.threshold}",
                            f"Observed store rating {a.rating:.2f}.", {"rating": a.rating}, f"r{rule.id}:{a.id}:{today}")
            elif rule.metric == "new_version":
                vers = [s for s in snaps if s.version]
                if len(vers) >= 2 and vers[-1].version != vers[-2].version:
                    n = _notify(db, org_id, rule, a, rule.metric, f"{a.name} released version {vers[-1].version}",
                                f"Previous observed version: {vers[-2].version}.",
                                {"from": vers[-2].version, "to": vers[-1].version}, f"r{rule.id}:{a.id}:v{vers[-1].version}")
            elif rule.metric == "installs_bracket_up":
                inst = [s for s in snaps if s.min_installs]
                if len(inst) >= 2 and inst[-1].min_installs > inst[-2].min_installs:
                    n = _notify(db, org_id, rule, a, rule.metric, f"{a.name} reached {inst[-1].installs or inst[-1].min_installs} installs",
                                f"Public Google Play bracket moved up from {inst[-2].installs or inst[-2].min_installs}.",
                                {"from": inst[-2].min_installs, "to": inst[-1].min_installs},
                                f"r{rule.id}:{a.id}:i{inst[-1].min_installs}")
            elif rule.metric == "ratings_growth" and last:
                g = tracking.growth(snaps).get(last.country, {})
                delta = g.get("ratings_delta_7d")
                if delta is not None and delta >= rule.threshold:
                    n = _notify(db, org_id, rule, a, rule.metric, f"{a.name} gained {delta:,} ratings in {g['ratings_window_7d']} days",
                                "Observed rating-count growth (public store data).", {"delta": delta}, f"r{rule.id}:{a.id}:{today}")
            elif rule.metric == "rank_move":
                for m in moves.get(a.id, []):
                    if m["change"] is not None and abs(m["change"]) >= rule.threshold:
                        direction = "up" if m["change"] > 0 else "down"
                        n = _notify(db, org_id, rule, a, rule.metric,
                                    f"{a.name} moved {direction} {abs(m['change'])} places ({m['country'].upper()} {m['chart']})",
                                    f"Now #{m['rank']}, was #{m['previous_rank']} a week ago.", m,
                                    f"r{rule.id}:{a.id}:{m['country']}:{m['category_id']}:{m['chart']}:{m['captured_at']}")
                        if n:
                            created.append(n)
                n = None
            if n:
                created.append(n)
        rule.last_evaluated_at = utcnow()
    db.commit()
    if created:
        _deliver_slack(db, org_id, created)
    return created


def _keyword_rule(db: Session, org_id: int, rule: AlertRule, own_ids: set) -> List[Notification]:
    out = []
    for kw in db.scalars(select(TrackedKeyword).where(TrackedKeyword.org_id == org_id)):
        hours = list(db.scalars(select(KeywordRank.captured_hour).where(
            KeywordRank.term == kw.term, KeywordRank.store == kw.store, KeywordRank.country == kw.country)
            .distinct().order_by(KeywordRank.captured_hour.desc()).limit(2)))
        if len(hours) < 2:
            continue
        now = {r.app_id: r.position for r in db.scalars(select(KeywordRank).where(
            KeywordRank.term == kw.term, KeywordRank.store == kw.store, KeywordRank.country == kw.country,
            KeywordRank.captured_hour == hours[0]))}
        before = {r.app_id: r.position for r in db.scalars(select(KeywordRank).where(
            KeywordRank.term == kw.term, KeywordRank.store == kw.store, KeywordRank.country == kw.country,
            KeywordRank.captured_hour == hours[1]))}
        for app_id in own_ids & (set(now) | set(before)):
            p0, p1 = before.get(app_id), now.get(app_id)
            if p0 is None or p1 is None or abs(p0 - p1) < rule.threshold:
                continue
            a = db.get(App, app_id)
            n = _notify(db, org_id, rule, a, "keyword_move",
                        f"“{kw.term}”: {a.name} moved from #{p0} to #{p1} ({kw.country.upper()})",
                        "Observed public search-result position.", {"term": kw.term, "from": p0, "to": p1},
                        f"r{rule.id}:{app_id}:{kw.id}:{hours[0].isoformat()}")
            if n:
                out.append(n)
    return out


def _deliver_slack(db: Session, org_id: int, notes: List[Notification]) -> None:
    settings = db.get(OrgSettings, org_id)
    if not settings or not settings.slack_webhook_url:
        return
    text = "\n".join(f"• {n.title}" for n in notes[:20])
    try:
        r = httpx.post(settings.slack_webhook_url, json={"text": f"Eshvyn Intelligence alerts:\n{text}"}, timeout=10)
        ok = r.status_code < 300
    except httpx.HTTPError as exc:
        ok = False
        log.warning("Slack delivery failed: %s", exc)
    for n in notes:
        n.delivered = {**(n.delivered or {}), "slack": ok}
    db.commit()


def evaluate_all(db: Session) -> int:
    from app.models import Organization
    total = 0
    for org in db.scalars(select(Organization)):
        total += len(evaluate_org(db, org.id))
    return total
