from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.discovery import discover
from app.security import require_role
from app.models import User
from app.serializers import app_row, publisher_brief
from app import estimates
from collectors.base import ProviderError

router = APIRouter(prefix="/api/discover", tags=["discovery"])


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    store: str = Field(default="google_play", pattern="^(google_play|ios)$")
    country: str = Field(default="pk", pattern="^[a-z]{2}$")
    kind: str = Field(default="auto", pattern="^(auto|apps|publisher)$")


@router.post("")
def search(body: SearchIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    try:
        apps, meta = discover(db, body.query, body.store, body.country, body.kind)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except ProviderError as exc:
        raise HTTPException(502, "Live store request failed: " + str(exc))
    est = estimates.load(db, [a.id for a in apps], body.country)
    publishers = {a.publisher_id: publisher_brief(a.publisher) for a in apps if a.publisher_id}
    return {"data": [app_row(a, est=est.get(a.id)) for a in apps], "publishers": list(publishers.values()), "meta": meta}
