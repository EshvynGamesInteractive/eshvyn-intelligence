import datetime as dt

from app.models import App, Organization, PlayListing, TrackedApp, User


def own(db, name="My Game", genre="Action", kind="own", installs=1000):
    org = db.query(Organization).first()
    user = db.query(User).first()
    a = App(store="google_play", external_id=name.lower().replace(" ", "."), name=name, primary_genre=genre, is_game=True)
    db.add(a); db.flush()
    db.add(TrackedApp(org_id=org.id, app_id=a.id, kind=kind, added_by=user.id))
    db.add(PlayListing(app_id=a.id, installs=f"{installs}+", min_installs=installs, max_installs=installs))
    db.commit()
    return a


def days(n):
    return [(dt.date.today() - dt.timedelta(days=n - i)).isoformat() for i in range(n)]


def test_import_preview_and_metrics_from_gameanalytics_style_csv(client, owner, db):
    a = own(db)
    lines = ["Date,DAU,MAU,New Users,Sessions,Avg Session Length,Retention D1,Retention D7"]
    for i, d in enumerate(days(14)):
        lines.append(f"{d},{100 + i * 10},1000,40,300,05:00,40%,0.15")
    csv = "\n".join(lines)
    prev = client.post(f"/api/usage/{a.id}/import", json={"csv": csv, "source": "GameAnalytics"}).json()
    assert prev["preview"] and prev["rows"] == 14 and prev["countries"] == ["ww"]
    assert client.get(f"/api/usage/{a.id}/metrics").json()["series"] == []      # preview saves nothing
    done = client.post(f"/api/usage/{a.id}/import", json={"csv": csv, "source": "GameAnalytics", "preview": False}).json()
    assert done["new"] == 14
    m = client.get(f"/api/usage/{a.id}/metrics").json()
    s = m["summary"]
    assert s["avg_dau"] == 165.0 and s["latest_mau"] == 1000 and s["days_with_data"] == 14
    assert s["session_minutes"] == 5.0 and s["ret_d1"] == 40.0 and s["ret_d7"] == 15.0 and s["ret_d14"] is None
    assert s["churn_d30"] is None                     # no D30 supplied: unknown, not 100%
    assert m["series"][0]["dau_mau"] == 10.0 and m["series"][0]["sessions_per_user"] == 3.0
    g = m["growth"]
    assert g["previous_avg"] == 130.0 and g["current_avg"] == 200.0 and round(g["dau_change_pct"], 1) == 53.8
    # Re-import fills new columns but keeps earlier ones.
    again = client.post(f"/api/usage/{a.id}/import", json={"csv": f"date,wau\n{days(14)[0]},500", "preview": False}).json()
    assert again["updated"] == 1
    first = client.get(f"/api/usage/{a.id}/metrics").json()["series"][0]
    assert first["wau"] == 500 and first["dau"] == 100 and first["ret_d1"] == 40.0


def test_country_rows_sum_without_inventing_mau_and_cities_are_separate(client, owner, db):
    a = own(db)
    d = days(2)[0]
    csv = (f"date,country,city,dau,mau,new_users,ret_d1\n{d},PK,,300,5000,100,50\n{d},US,,100,2000,300,30\n"
           f"{d},PK,Karachi,120,,,\n{d},PK,Lahore,80,,,")
    client.post(f"/api/usage/{a.id}/import", json={"csv": csv, "preview": False})
    m = client.get(f"/api/usage/{a.id}/metrics").json()
    day = m["series"][0]
    assert day["dau"] == 400 and day["mau"] is None and day["basis"] == "sum of 2 countries"
    assert day["ret_d1"] == 35.0                      # weighted by new users: (50*100 + 30*300) / 400
    assert [g["country"] for g in m["geography"]] == ["pk", "us"] and m["geography"][0]["share_pct"] == 75.0
    assert [x["city"] for x in m["metros"]] == ["Karachi", "Lahore"] and m["metros"][0]["share_pct"] == 60.0
    pk = client.get(f"/api/usage/{a.id}/metrics?country=pk").json()["series"][0]
    assert pk["dau"] == 300 and pk["ret_d1"] == 50.0


def test_validation_permissions_and_clear(client, owner, db):
    a = own(db)
    rival = own(db, "Rival", kind="competitor")
    future = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    bad = [("date,dau\n2026-13-01,5", 422), (f"date,dau\n{future},5", 422), ("date,dau\n2026-01-01,-5", 422),
           ("date,ret_d1\n2026-01-01,150", 422), ("foo,bar\n1,2", 422), ("date,dau\n2026-01-01,5\n2026-01-01,6", 422)]
    for csv, code in bad:
        assert client.post(f"/api/usage/{a.id}/import", json={"csv": csv}).status_code == code, csv
    assert client.post(f"/api/usage/{rival.id}/import", json={"csv": "date,dau\n2026-01-01,5"}).status_code == 404
    assert client.get(f"/api/usage/{rival.id}/metrics").status_code == 404
    client.post(f"/api/usage/{a.id}/import", json={"csv": "date,dau\n2026-01-01,5", "preview": False})
    assert client.get("/api/usage/apps").json()["data"][0]["rows"] == 1
    assert client.delete(f"/api/usage/{a.id}/data").json()["deleted"] == 1
    client.cookies.clear()
    assert client.get("/api/usage/apps").status_code == 401


def test_benchmark_targets_and_install_base(client, owner, db):
    a = own(db, "Mine", genre="Puzzle", installs=1000)
    own(db, "Rival", genre="Puzzle", kind="competitor", installs=3000)
    other = App(store="google_play", external_id="x", name="Other puzzle", primary_genre="Puzzle", is_game=True)
    db.add(other); db.flush(); db.add(PlayListing(app_id=other.id, max_installs=6000)); db.commit()
    client.post(f"/api/usage/{a.id}/import", json={"csv": f"date,dau,ret_d1\n{days(3)[0]},50,30", "preview": False})
    assert client.put("/api/usage/targets", json={"targets": {"ret_d1": 35, "dau_mau": 20}}).json()["targets"] == {"ret_d1": 35, "dau_mau": 20}
    assert client.put("/api/usage/targets", json={"targets": {"ret_d1": 150}}).status_code == 422
    assert client.put("/api/usage/targets", json={"targets": {"made_up": 1}}).status_code == 422
    b = client.get("/api/usage/benchmark").json()
    assert b["targets"]["ret_d1"] == 35 and b["apps"][0]["summary"]["ret_d1"] == 30.0
    ib = client.get("/api/usage/install-base").json()["data"]
    mine = next(r for r in ib if r["name"] == "Mine")
    assert mine["install_counter"] == 1000 and mine["genre_apps"] == 3 and mine["genre_share_pct"] == 10.0
    assert [r["name"] for r in ib] == ["Rival", "Mine"]


def test_retention_scale_is_per_column_and_young_cohorts_are_dropped(client, owner, db):
    a = own(db)
    ds = days(40)
    # Plain percents with a sub-1% value: 0.8 must stay 0.8%, not become 80%. D30 column given as fractions.
    lines = ["date,new_users,ret_d1,ret_d30"]
    for i, d in enumerate(ds):
        lines.append(f"{d},100,{'0.8' if i == 0 else '40'},{'0.05' if i < 5 else '0'}")
    r = client.post(f"/api/usage/{a.id}/import", json={"csv": "\n".join(lines), "preview": False})
    assert r.status_code == 200, r.text
    s = client.get(f"/api/usage/{a.id}/metrics").json()
    first = s["series"][0]
    assert first["ret_d1"] == 0.8 and first["ret_d30"] == 5.0 and first["churn_d30"] == 95.0
    by = {x["date"]: x for x in s["series"]}
    assert by[ds[-1]]["ret_d1"] is None               # yesterday's cohort has no day 1 yet
    assert by[ds[-1]]["ret_d30"] is None and by[ds[-20]]["ret_d30"] is None   # 0% from immature cohorts is dropped
    assert by[ds[8]]["ret_d30"] == 0.0                # a mature cohort's real 0% is kept
    # Average over the 39 mature D1 cohorts: (0.8 + 38*40) / 39
    assert s["summary"]["ret_d1"] == round((0.8 + 38 * 40) / 39, 2)


def test_retention_benchmarks_follow_the_store_genre(client, owner, db):
    from app import retention_benchmarks as rb
    for g, m in rb.GENRE_MONTHLY.items():                # 16 genres, 12 months each, every metric
        assert all(len(m[k]) == 12 for k in ("d1", "d7", "d28")), g
    a = own(db, genre="Adventure")
    r = client.get(f"/api/usage/retention-benchmarks?app_id={a.id}").json()
    assert r["matched"] and r["benchmark"]["genre"] == "Adventure"
    assert r["benchmark"]["d1"] == round(sum(rb.GENRE_MONTHLY["Adventure"]["d1"]) / 12, 2)
    assert r["source"]["publisher"] == "GameAnalytics" and r["meta"]["provenance"] == "published"
    assert client.get("/api/usage/retention-benchmarks?genre=Sports (Games)").json()["benchmark"]["genre"] == "Sports"
    assert client.get("/api/usage/retention-benchmarks?genre=Music").status_code == 422
    music = own(db, "Beat Game", genre="Music (Games)")
    m = client.get(f"/api/usage/retention-benchmarks?app_id={music.id}").json()
    assert m["matched"] is False and m["benchmark"] is None and len(m["genres"]) == 16
    rival = own(db, "Rival", kind="competitor")
    assert client.get(f"/api/usage/retention-benchmarks?app_id={rival.id}").status_code == 404
