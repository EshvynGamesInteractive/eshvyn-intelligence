import datetime as dt

from app import gameiq
from app.models import App, RankSnapshot

TODAY = dt.date.today()


def game(db, name, genre, desc, released_days_ago=400, rating_count=100):
    a = App(store="google_play", external_id=name.lower().replace(" ", "."), name=name, primary_genre=genre, is_game=True,
            description=desc, release_date=TODAY - dt.timedelta(days=released_days_ago), rating_count=rating_count,
            screenshots=["https://play-lh.googleusercontent.com/s1", "https://evil.example/x.png"])
    db.add(a); db.flush()
    return a


def chart(db, day_offset, apps_in_order, chart="free"):
    hour = dt.datetime.combine(TODAY - dt.timedelta(days=day_offset), dt.time(9))
    for i, a in enumerate(apps_in_order, 1):
        db.add(RankSnapshot(captured_hour=hour, store="google_play", country="pk", category_id="GAME", chart=chart,
                            rank=i, app_id=a.id, device="android"))


def setup(db):
    racer = game(db, "Drift King", "Racing", "Drift racing with leaderboards and daily rewards. Join a clan.", 30)
    racer2 = game(db, "Truck Race", "Racing", "Truck racing. Customize your truck with skins.", 500)
    idle = game(db, "Idle Farm", "Simulation", "Idle farming tycoon with live events.", 20)
    builder = game(db, "City Maker", "Simulation", "City builder. Build your city.", 200)
    puzzle = game(db, "Block Fun", "Puzzle", "Relaxing puzzle.", 900)
    chart(db, 6, [puzzle, builder, racer2])            # early days: puzzle/sim/racing
    chart(db, 5, [puzzle, builder, racer2])
    chart(db, 1, [racer, idle, racer2])                # recent: racing + idle rise
    chart(db, 0, [racer, idle, racer2])
    chart(db, 0, [racer], chart="grossing")
    db.commit()
    gameiq.tag_apps(db)
    return racer, racer2, idle, builder, puzzle


def test_genres_subgenres_features(client, owner, db):
    racer, racer2, idle, builder, puzzle = setup(db)
    g = client.get("/api/gameiq/genres").json()
    rows = {r["name"]: r for r in g["data"]}
    assert g["meta"]["chart_positions"] == 4 and g["meta"]["collected_games"] == 5
    assert rows["Racing"]["chart_positions"] == 3 and rows["Racing"]["chart_share"] == 0.75 and rows["Racing"]["collected_games"] == 2
    assert rows["Racing"]["demand_supply_ratio"] == round(0.75 / 0.4, 2) and rows["Puzzle"]["chart_positions"] == 0
    assert rows["Racing"]["examples"][0]["name"] in ("Drift King", "Truck Race")
    sub = client.get("/api/gameiq/subgenres", params={"genre": "Simulation"}).json()
    names = {r["name"] for r in sub["data"]}
    assert sub["genre"] == "Simulation" and {"idle", "city-builder"} <= names and "Racing" in sub["genres"]
    f = {r["name"]: r for r in client.get("/api/gameiq/features").json()["data"]}
    assert f["leaderboards"]["collected_games"] == 1 and f["leaderboards"]["chart_positions"] == 2
    assert "leaderboards" in f["leaderboards"]["top_phrases"] and f["customization"]["collected_games"] == 1


def test_trending_and_emerging(client, owner, db):
    setup(db)
    t = client.get("/api/gameiq/trending", params={"scheme": "genre"}).json()
    assert len(t["days"]) == 4 and t["meta"]["window_days"] == 2
    rows = {r["name"]: r for r in t["data"]}
    assert rows["Puzzle"]["change_pts"] < 0 and rows["Racing"]["recent_share"] > rows["Racing"]["early_share"]
    assert len(rows["Racing"]["series"]) == 4
    e = client.get("/api/gameiq/emerging", params={"scheme": "genre", "days": 90}).json()
    er = {r["name"]: r for r in e["data"]}
    assert er["Racing"]["launches_recent"] == 1 and er["Simulation"]["launches_recent"] == 1
    assert er["Racing"]["new_games_in_chart"] == 2 and er["Racing"]["examples"][0]["name"] == "Drift King"
    assert er["Simulation"]["launches_prior"] == 0 and er["Simulation"]["launch_growth_pct"] is None


def test_analyst_review_flow(client, owner, db, monkeypatch):
    racer, racer2, idle, builder, puzzle = setup(db)
    dims = {d["key"]: d for d in client.get("/api/gameiq/review/dimensions").json()["dimensions"]}
    assert set(dims) == {"core_loop", "meta", "camera", "art_style", "progression", "product_model"} and dims["camera"]["vision"]
    q = client.get("/api/gameiq/review/queue", params={"dimension": "camera"}).json()
    assert [g["name"] for g in q["data"][:3]] == ["Drift King", "Idle Farm", "Truck Race"]      # charting first, by position
    assert q["data"][0]["charting"] and q["meta"]["charting_games"] == 3
    put = lambda a, d, v, **k: client.put(f"/api/gameiq/review/{a.id}", json={"dimension": d, "values": v, **k})
    assert put(racer, "camera", ["Third-person"]).json()["saved"]
    assert put(racer2, "camera", ["Third-person"], source="ai_confirmed").status_code == 200
    assert put(idle, "camera", ["Top-down", "Isometric"]).status_code == 422          # single-value dimension
    assert put(idle, "camera", ["Made up"]).status_code == 422
    assert put(idle, "meta", ["Base / town building", "Events calendar"]).status_code == 200    # multi
    s = client.get("/api/gameiq/review/summary", params={"dimension": "camera"}).json()
    tp = {r["value"]: r for r in s["data"]}["Third-person"]
    assert tp["reviewed_games"] == 2 and tp["charting_games"] == 2 and tp["chart_positions"] == 3
    assert tp["share_of_reviewed_chart_positions"] == 1.0
    assert s["coverage"] == {"reviewed_games": 2, "charting_games": 3, "charting_reviewed": 2, "chart_positions": 4,
                             "chart_positions_reviewed": 3, "by_source": {"analyst": 1, "ai_confirmed": 1}}
    q2 = client.get("/api/gameiq/review/queue", params={"dimension": "camera"}).json()
    assert [g["name"] for g in q2["data"]][0] == "Idle Farm"                    # reviewed ones leave the queue
    assert client.delete(f"/api/gameiq/review/{racer.id}", params={"dimension": "camera"}).json()["deleted"]
    # Suggestions need a local vision model; screenshots only from store CDNs.
    from app.routers import gameiq_review as gr
    real_fetch = gr._fetch_screens
    monkeypatch.setattr(gr, "vision_models", lambda user: {"available": True, "models": ["llava:7b"]})
    fetched = []

    class R:
        status_code, headers, content = 200, {"content-type": "image/webp"}, b"img"
    monkeypatch.setattr(gr, "_fetch_screens", lambda urls, get=None: fetched.extend(urls) or ["aW1n"])

    class Gen:
        def raise_for_status(self): pass
        def json(self): return {"response": "Third-person."}
    monkeypatch.setattr(gr.httpx, "post", lambda *a, **k: Gen())
    sug = client.post(f"/api/gameiq/review/{racer.id}/suggest", json={"dimension": "camera", "model": "llava:7b"}).json()
    assert sug["suggestion"] == "Third-person" and "Not saved" in sug["note"]
    assert client.post(f"/api/gameiq/review/{racer.id}/suggest", json={"dimension": "core_loop", "model": "llava:7b"}).status_code == 422
    assert real_fetch(["https://evil.example/x.png", "http://play-lh.googleusercontent.com/a"], get=lambda *a, **k: R()) == []
    assert real_fetch(["https://play-lh.googleusercontent.com/ok"], get=lambda *a, **k: R()) == ["aW1n"]
