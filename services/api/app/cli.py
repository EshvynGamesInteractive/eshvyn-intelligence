"""Command-line entry points (native dev + cron).

  python -m app.cli init                 # create tables (SQLite) + seed reference data
  python -m app.cli collect-charts --countries us pk
  python -m app.cli enrich
  python -m app.cli reviews --limit 20
"""
from __future__ import annotations

import argparse

from sqlalchemy import select

from app.db import Base, SessionLocal, engine
from app.ingest import collect_charts, collect_reviews, enrich_apps
from app.models import App, RankSnapshot
from app.reference import seed_reference


def main() -> None:
    p = argparse.ArgumentParser("eshvyn")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    c = sub.add_parser("collect-charts")
    c.add_argument("--countries", nargs="*")
    c.add_argument("--genres", nargs="*")
    gp = sub.add_parser("collect-play")
    gp.add_argument("--countries", nargs="+", default=["us", "pk"])
    gp.add_argument("--categories", nargs="+", default=["APPLICATION", "GAME"])
    gp.add_argument("--charts", nargs="+", default=["free", "paid", "grossing"])
    gp.add_argument("--limit", type=int, default=50)
    gp.add_argument("--enrich-limit", type=int, default=40)
    e = sub.add_parser("enrich")
    e.add_argument("--country", default="us")
    e.add_argument("--all", action="store_true", help="re-enrich every app, not only new ones")
    r = sub.add_parser("reviews")
    r.add_argument("--limit", type=int, default=20)
    r.add_argument("--country", default="us")
    args = p.parse_args()

    if engine.dialect.name == "sqlite":
        from app.db_migrate import reconcile_sqlite
        reconcile_sqlite()
    db = SessionLocal()
    try:
        seed_reference(db)
        if args.cmd == "collect-charts":
            job = collect_charts(db, countries=args.countries, genres=args.genres)
            print(f"charts job {job.id}: {job.status} requests={job.requests_made} records={job.records_written}")
            if job.error:
                print(job.error)
            job = enrich_apps(db)
            print(f"enrich job {job.id}: {job.status} records={job.records_written}")
        elif args.cmd == "collect-play":
            from app.play_ingest import collect_play
            job = collect_play(db, countries=args.countries, categories=args.categories, charts=args.charts,
                               limit=args.limit, enrich_limit=args.enrich_limit)
            print(f"Google Play job {job.id}: {job.status} requests={job.requests_made} records={job.records_written}")
            if job.error:
                print(job.error)
                raise SystemExit(1)
        elif args.cmd == "enrich":
            job = enrich_apps(db, country=args.country, only_missing=not args.all, limit=100000)
            print(f"enrich job {job.id}: {job.status} records={job.records_written}")
        elif args.cmd == "reviews":
            # top charting apps first
            ids = [i for (i,) in db.execute(select(RankSnapshot.app_id).where(RankSnapshot.store == "ios", RankSnapshot.rank <= 10).distinct()
                                            .limit(args.limit))]
            for app in db.scalars(select(App).where(App.id.in_(ids))):
                job = collect_reviews(db, app, country=args.country)
                print(f"reviews {app.name}: {job.records_written}")
        else:
            print("initialised")
    finally:
        db.close()


if __name__ == "__main__":
    main()
