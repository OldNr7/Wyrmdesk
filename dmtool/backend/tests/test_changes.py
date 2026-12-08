"""Pages load again when the server reports a change (changes.py, /ws/changes), instead of polling."""
import json

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from conftest import make_character, make_monster

from app import changes, internal, run
from app.combat.main import app as combat_app
from app.combat.public import app as combat_public_app
from app.main import app as main_app
from app.public import app as public_app


def test_write_reaches_open_pages(client, campaign):
    with TestClient(run.main_app) as c, c.websocket_connect("/ws/changes") as ws:
        first = json.loads(ws.receive_text())  # on connect: load what was missed
        assert first["type"] == "changed"
        make_character(c, campaign["id"])
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "changed" and msg["rev"] > first["rev"]


def test_players_port_has_changes_too(public):
    with TestClient(run.public_app) as c, c.websocket_connect("/ws/changes") as ws:
        assert json.loads(ws.receive_text())["type"] == "changed"


def test_reading_writes_nothing(client, public, campaign, monkeypatch):
    """What pages load after a change must not write, or every change would set off another one.
    Only the Stream Deck's actions (/api/remote/…, plain GET) write."""
    char = make_character(client, campaign["id"])
    mon = make_monster(client)
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": "Kampf"}).json()
    client.put("/tracker/api/display/encounter", json={"encounter_id": enc["id"]})
    writes = []
    monkeypatch.setattr(internal, "_data_listeners", [lambda: writes.append(1)])
    ids = {"campaign_id": campaign["id"], "character_id": char["id"], "char_id": char["id"],
           "encounter_id": enc["id"], "monster_id": mon["id"], "id": char["id"]}
    writing, checked = [], 0
    for app, prefix, c in [(main_app, "", client), (combat_app, "/tracker", client),
                           (public_app, "", public), (combat_public_app, "/anzeige/tracker", public)]:
        for route in app.routes:
            if not isinstance(route, APIRoute) or "GET" not in route.methods:
                continue
            if "/api/remote/" in route.path and not route.path.endswith("/state"):
                continue
            if "backup" in route.path or "export" in route.path:  # downloads, slow and beside the point
                continue
            try:
                path = route.path.format(**ids)
            except KeyError:
                continue
            before = len(writes)
            c.get(prefix + path, params={"campaign_id": campaign["id"]})
            checked += 1
            if len(writes) != before:
                writing.append(prefix + route.path)
    assert checked > 25
    assert writing == []


def test_battlemap_reports_nothing(client, monkeypatch):
    """The battlemap's writes (tokens dragged, fog) go over its own WebSockets, not to every tablet."""
    writes = []
    monkeypatch.setattr(internal, "_data_listeners", [lambda: writes.append(1)])
    from app.battlemap.db import get_conn, set_setting
    with get_conn() as conn:
        set_setting(conn, "blackout", True)
    assert writes == []


def test_mark_without_server_is_quiet():
    changes.mark()  # no event loop: nobody to tell, no error
