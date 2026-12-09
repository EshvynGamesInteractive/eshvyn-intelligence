from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import scheduler
from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.reference import seed_reference
from app.routers import admin, apps, auth, charts, collect, publishers, workspace, discovery, my_apps, aso, alerts, dashboard, gameiq, steam, extras, custom_dashboards, app_intel, store_intel, publisher_intel, aso_intel, advertising, advertising_intel, usage_intel, gameiq_pages, gameiq_review, monetization, liveops, pc_console, trend_finder, intel_data, genai, sdk_intel, pk_studios

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _init_db() -> None:
    # Native dev convenience; production runs `alembic upgrade head` before start.
    if engine.dialect.name == "sqlite":
        from app.db_migrate import reconcile_sqlite
        reconcile_sqlite()
    db = SessionLocal()
    try:
        seed_reference(db)
    finally:
        db.close()


def create_app(create_tables: bool = True) -> FastAPI:
    s = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if create_tables:
            _init_db()
            scheduler.start()
        yield
        scheduler.stop()

    app = FastAPI(title="Eshvyn Intelligence API", version="0.1.0", lifespan=lifespan,
                  description="Independent app & game market intelligence. Every metric carries provenance: "
                              "observed, estimated, first_party, licensed, synthetic_demo or unavailable.")
    lan_regex = r"^https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|192\.168\.\d+\.\d+)(:\d+)?$" if s.env != "production" else None
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_origin_regex=lan_regex,
                       allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
    for r in (auth, apps, charts, publishers, workspace, admin, collect, discovery, my_apps, aso, alerts, dashboard, gameiq, steam, extras, custom_dashboards, app_intel, store_intel, publisher_intel, aso_intel, advertising, advertising_intel, usage_intel, gameiq_pages, gameiq_review, monetization, liveops, pc_console, trend_finder, intel_data, genai, sdk_intel, pk_studios):
        app.include_router(r.router)

    @app.get("/api/health", tags=["meta"])
    def health():
        return {"status": "ok", "env": s.env, "database": engine.dialect.name}

    return app


app = create_app()
