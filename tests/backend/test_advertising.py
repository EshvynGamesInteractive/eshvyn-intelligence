from app.models import AdResearchCreative, Organization


def payload(**changes):
    return dict(title="Test creative", advertiser="Example studio", network="Example network", format="image",
                source_url="https://example.com/ad/1", first_seen="2026-01-01", last_seen="2026-01-02", **changes)


def test_library_lifecycle_and_isolation(client, owner, db):
    other = Organization(name="Other")
    db.add(other)
    db.flush()
    private = AdResearchCreative(org_id=other.id, payload=payload())
    db.add(private)
    db.commit()
    assert client.get('/api/advertising/creatives').json()['data'] == []
    assert client.delete(f'/api/advertising/creatives/{private.id}').status_code == 404
    assert client.post(f'/api/advertising/creatives/{private.id}/bookmark',json={'bookmarked':True}).status_code == 404
    row = client.post('/api/advertising/creatives',json=payload()).json()
    ident = row['id']
    assert row['provenance']=='user_supplied'
    assert client.get('/api/advertising/creatives?q=EXAMPLE&format=image').json()['meta']['total']==1
    assert client.get('/api/advertising/creatives?format=video').json()['data']==[]
    assert client.get('/api/advertising/creatives?bookmarked=true').json()['data']==[]
    assert client.post(f'/api/advertising/creatives/{ident}/bookmark',json={'bookmarked':True}).json()['bookmarked']
    assert client.get('/api/advertising/creatives?bookmarked=true').json()['meta']['total']==1
    edited=payload(); edited['title']='Edited'
    assert client.put(f'/api/advertising/creatives/{ident}',json=edited).json()['title']=='Edited'
    assert client.delete(f'/api/advertising/creatives/{ident}').status_code==200
    assert client.get('/api/advertising/creatives').json()['data']==[]


def test_invalid_inputs_and_auth(client, owner):
    for key,value in [('source_url','javascript:alert(1)'),('media_url','data:text/html,hi'),('title',' '),('country','Pakistan'),('last_seen','2025-01-01'),('first_seen','2099-01-01')]:
        data=payload();data[key]=value
        assert client.post('/api/advertising/creatives',json=data).status_code==422
    assert client.get('/api/advertising/creatives').json()['data']==[]
    client.cookies.clear()
    assert client.get('/api/advertising/creatives').status_code==401


def test_daily_sync_imports_matched_ad_samples(client, owner, db):
    from app.models import Publisher, PublisherAdActivity
    from app.routers.advertising_intel import sync_observed_ads

    def sample(cid, last="2026-02-01", fmt="video", region="us"):
        return {"id": cid, "region": region, "format": fmt, "first": "2026-01-01", "last": last,
                "url": f"https://adstransparency.google.com/advertiser/AR1/creative/{cid}"}

    p1 = Publisher(store="google_play", external_id="d1", name="Matched Studio")
    p2 = Publisher(store="google_play", external_id="d2", name="Unmatched Studio")
    db.add_all([p1, p2]); db.flush()
    db.add_all([
        PublisherAdActivity(publisher_id=p1.id, status="matched", advertiser_name="Matched Studio Ltd", advertiser_id="AR1",
                            sample=[sample("CR1"), sample("CR2", fmt="image"), {"id": "broken"}]),
        PublisherAdActivity(publisher_id=p2.id, status="no_match", sample=[sample("CR9")]),
    ])
    db.commit()

    assert sync_observed_ads(db) == {"added": 2, "advertisers": 1}
    rows = client.get('/api/advertising/creatives').json()['data']
    assert {r['title'] for r in rows} == {"Matched Studio Ltd · CR1", "Matched Studio Ltd · CR2"}
    assert all(r['provenance'] == 'observed' and r['country'] == 'US' for r in rows)

    # User annotations survive later syncs; only last-seen moves forward; nothing is duplicated.
    cr1 = next(r for r in rows if r['title'].endswith('CR1'))
    edit = {k: cr1[k] for k in ('title','advertiser','network','format','source_url','country','first_seen','last_seen')}
    assert client.put(f"/api/advertising/creatives/{cr1['id']}", json={**edit, 'messaging': 'Match three!', 'cta': 'Install'}).status_code == 200
    act = db.get(PublisherAdActivity, p1.id)
    act.sample = [sample("CR1", last="2026-03-01"), sample("CR2", fmt="image")]
    db.commit()
    assert sync_observed_ads(db)["added"] == 0
    updated = client.get(f"/api/advertising/creatives").json()['data']
    cr1 = next(r for r in updated if r['title'].endswith('CR1'))
    assert len(updated) == 2 and cr1['last_seen'] == '2026-03-01' and cr1['messaging'] == 'Match three!' and cr1['cta'] == 'Install'


def test_preview_parser_reads_video_game_store_and_cta():
    from app.ad_previews import parse_preview
    # Shaped like Google's content.js: HTML inside JS escapes and HTML entities.
    js = ('x("\\x3ca data-asoch-targets\\x3d\\x22ad0,ochAppName\\x22 dir\\x3d\\x22auto\\x22\\x3eRoyal Match\\x3c/a\\x3e'
          '\\x3cdiv class\\x3d\\x22ns-e-70 install-button cta-animation\\x22 id\\x3d\\x22install-button\\x22\\x3e'
          '\\x3cspan class\\x3d\\x22ns-e-71\\x22\\x3eInstallieren\\x3c/span\\x3e\\x3c/div\\x3e'
          '\\x26quot;https://i1.ytimg.com/vi/DBkQ7Xh6ZGk/mqdefault.jpg\\x26quot;'
          'adurl\\x3dhttps%3A%2F%2Fplay.google.com%2Fstore%2Fapps%2Fdetails%3Fid%3Dcom.dreamgames.royalmatch\\x26quot;")')
    p = parse_preview(js)
    assert p["video_id"] == "DBkQ7Xh6ZGk" and p["thumbnail"] == "https://i.ytimg.com/vi/DBkQ7Xh6ZGk/hqdefault.jpg"
    assert p["app_name"] == "Royal Match" and p["cta"] == "Install"
    assert p["store_url"] == "https://play.google.com/store/apps/details?id=com.dreamgames.royalmatch"
    image = parse_preview('"<img src=\\"https://tpc.googlesyndication.com/simgad/123456\\">"')
    assert image["image"] == "https://tpc.googlesyndication.com/simgad/123456" and image["video_id"] == ""
    assert parse_preview("function(){}") == {k: "" for k in p}


def test_enrich_previews_fills_blanks_keeps_user_values_and_stops_when_blocked(client, owner, db):
    from app.ad_previews import PreviewBlocked
    from app.routers.advertising_intel import enrich_previews
    org = db.query(Organization).first()
    base = payload(provenance="observed", preview_url="https://displayads-formats.googleusercontent.com/ads/preview/content.js?a=1")
    mine = AdResearchCreative(org_id=org.id, payload={**base, "cta": "My CTA", "source_url": "https://example.com/ad/2"})
    blank = AdResearchCreative(org_id=org.id, payload={**base})
    shot = AdResearchCreative(org_id=org.id, payload={**payload(provenance="observed"), "source_url": "https://example.com/ad/3",
                                                       "direct_image": "https://tpc.googlesyndication.com/archive/simgad/9"})
    user_row = AdResearchCreative(org_id=org.id, payload={**payload(), "source_url": "https://example.com/ad/4"})
    db.add_all([mine, blank, shot, user_row]); db.commit()
    info = {"video_id": "abcdefghijk", "thumbnail": "https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg", "image": "",
            "app_name": "Royal Match", "cta": "Install", "store_url": "https://play.google.com/store/apps/details?id=x", "headline": ""}
    assert enrich_previews(db, fetch=lambda url: info)["enriched"] == 3
    db.refresh(mine); db.refresh(blank); db.refresh(shot); db.refresh(user_row)
    assert mine.payload["cta"] == "My CTA" and mine.payload["promoted_app"] == "Royal Match"
    assert blank.payload["cta"] == "Install" and blank.payload["cta_source"] == "ad_preview" and blank.payload["video_id"] == "abcdefghijk"
    assert shot.payload["thumbnail"] == shot.payload["media_url"] == "https://tpc.googlesyndication.com/archive/simgad/9"
    assert "preview_at" not in user_row.payload            # user-supplied records are never fetched
    assert enrich_previews(db, fetch=lambda url: info)["enriched"] == 0   # each creative is read once

    again = AdResearchCreative(org_id=org.id, payload={**base, "source_url": "https://example.com/ad/5"})
    db.add(again); db.commit()
    def blocked(url): raise PreviewBlocked("429")
    assert enrich_previews(db, fetch=blocked) == {"enriched": 0, "failed": 0, "remaining": 1, "stopped": "rate_limited"}
    # Editing keeps the preview fields the form does not show.
    row = client.get('/api/advertising/creatives').json()['data']
    b = next(r for r in row if r['id'] == blank.id)
    form = {k: b[k] for k in ('title','advertiser','network','format','source_url','first_seen','last_seen')}
    after = client.put(f"/api/advertising/creatives/{blank.id}", json={**form, 'messaging': 'note'}).json()
    assert after['video_id'] == 'abcdefghijk' and after['promoted_app'] == 'Royal Match' and after['provenance'] == 'observed'
