"""Organization-private creative research library. Records are user supplied, not a market census."""
from datetime import date
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AdResearchCreative, AuditLog, User
from app.security import current_user, require_role

router = APIRouter(prefix="/api/advertising", tags=["advertising"])


class CreativeIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    advertiser: str = Field(min_length=1, max_length=200)
    network: str = Field(min_length=1, max_length=100)
    format: Literal["image", "video", "playable", "text", "other"] = "image"
    source_url: str = Field(max_length=2000)
    media_url: str = Field(default="", max_length=2000)
    country: str = Field(default="", pattern=r"^([A-Z]{2})?$")
    first_seen: date
    last_seen: date
    messaging: str = Field(default="", max_length=5000)
    cta: str = Field(default="", max_length=120)
    publisher: str = Field(default="", max_length=200)
    campaign: str = Field(default="", max_length=200)
    placement: str = Field(default="", max_length=120)
    variation_group: str = Field(default="", max_length=200)

    @field_validator("title", "advertiser", "network")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Must not be blank")
        return value.strip()

    @field_validator("source_url", "media_url")
    @classmethod
    def web_url(cls, value, info):
        if not value and info.field_name == "media_url":
            return value
        p = urlparse(value)
        if p.scheme not in ("https", "http") or not p.hostname or p.username or p.password:
            raise ValueError("Use a public http(s) URL without credentials")
        return value

    @model_validator(mode="after")
    def dates(self):
        if self.first_seen > self.last_seen or self.last_seen > date.today():
            raise ValueError("First seen must be before last seen; dates cannot be in the future")
        return self


def output(row):
    return {**row.payload, "id": row.id, "bookmarked": row.bookmarked,
            "created_at": row.created_at, "provenance": row.payload.get("provenance", "user_supplied")}


def get_row(db, user, creative_id):
    row = db.get(AdResearchCreative, creative_id)
    if not row or row.org_id != user.org_id:
        raise HTTPException(404, "Creative not found")
    return row


@router.get("/creatives")
def library(q: str = "", format: str = "", bookmarked: bool = False,
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AdResearchCreative).where(AdResearchCreative.org_id == user.org_id)
                      .order_by(AdResearchCreative.id.desc())).all()
    data = [output(r) for r in rows if (not bookmarked or r.bookmarked)
            and (not format or r.payload["format"] == format)
            and (not q or q.casefold() in " ".join(str(v) for v in r.payload.values()).casefold())]
    return {"data": data, "meta": {"total": len(data), "scope": "Your workspace's supplied creative records"}}


@router.post("/creatives")
def create(body: CreativeIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    row = AdResearchCreative(org_id=user.org_id, payload=body.model_dump(mode="json"))
    db.add(row)
    db.flush()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="advertising.create", target=str(row.id)))
    db.commit()
    return output(row)


# Filled by imports/previews, not by the edit form; kept when a user edits a creative.
SYSTEM_FIELDS = ("provenance", "source", "fetched_at", "ai_analysis", "preview_url", "direct_image", "days_shown", "preview_at",
                 "preview_error", "video_id", "thumbnail", "promoted_app", "store_url", "ad_headline", "cta_source",
                 "library_id", "reach", "reach_label", "platforms", "video_url", "active")


@router.put("/creatives/{creative_id}")
def update(creative_id: int, body: CreativeIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    row = get_row(db, user, creative_id)
    # Keep system fields the form does not edit (observation provenance, source, fetch time, AI analysis).
    kept = {k: v for k, v in row.payload.items() if k in SYSTEM_FIELDS}
    row.payload = {**body.model_dump(mode="json"), **kept}
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="advertising.update", target=str(row.id)))
    db.commit()
    return output(row)


class BookmarkIn(BaseModel):
    bookmarked: bool


@router.post("/creatives/{creative_id}/bookmark")
def bookmark(creative_id: int, body: BookmarkIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    row = get_row(db, user, creative_id)
    row.bookmarked = body.bookmarked
    db.commit()
    return output(row)


@router.delete("/creatives/{creative_id}")
def delete(creative_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    row = get_row(db, user, creative_id)
    db.delete(row)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="advertising.delete", target=str(row.id)))
    db.commit()
    return {"deleted": creative_id}
