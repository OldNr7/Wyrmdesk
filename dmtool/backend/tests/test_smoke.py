"""Start-up and the pages of every part."""
import sqlite3

import pytest

from app.db import DB_PATH


def test_database_in_wal_mode(client):
    conn = sqlite3.connect(DB_PATH)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        conn.close()


def test_start_twice_is_harmless(client, campaign):
    """Schema and migrations run on every start; a second run changes nothing and loses nothing."""
    from app.combat import db as combat_db
    from app.battlemap import db as map_db
    from app.db import init_db
    init_db()
    combat_db.init_db()
    map_db.init_db()
    names = [c["name"] for c in client.get("/api/campaigns").json()["campaigns"]]
    assert names == ["Testkampagne"]


@pytest.mark.parametrize("path", ["/", "/tracker/", "/map/", "/handbuch/de/"])
def test_dm_pages(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


@pytest.mark.parametrize("path", ["/", "/spieler/", "/anzeige/tracker/", "/beamer/"])
def test_public_pages(public, path):
    r = public.get(path)
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


def test_part_paths_without_slash_redirect(client):
    r = client.get("/tracker", follow_redirects=False)
    assert r.status_code in (302, 307)
    assert r.headers["location"] == "/tracker/"


def test_json_is_compressed(client, campaign):
    for i in range(30):
        client.post("/api/monsters/custom", json={"name": f"Monster {i}", "max_hp": 10, "ac": 12,
                                                    "notes": "x" * 100})
    r = client.get("/api/monsters/custom", headers={"accept-encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers.get("content-encoding") == "gzip"
    assert len(r.json()) == 30


def test_campaign_list_reaches_tracker_in_process(client, campaign):
    """/api/campaigns asks the tracker through internal.py; it answers without a network."""
    body = client.get("/api/campaigns").json()
    assert body["tracker_ok"] is True
