"""Battlemap: a rules-lookup card on the beamer and its text size (A−/A+)."""

from app.battlemap import live
from app.battlemap.db import get_conn

from conftest import make_monster


def test_lookup_card_and_scale_reach_the_beamer(client, campaign):
    monster = make_monster(client, "Orc")
    assert client.get("/map/api/settings").json()["lookup_scale"] == 1.0

    assert client.patch("/map/api/settings", json={"lookup_scale": 5}).status_code == 422
    assert client.patch("/map/api/settings", json={"lookup_scale": 0.1}).status_code == 422
    r = client.patch("/map/api/settings", json={
        "lookup": {"kind": "monster", "id": monster["id"]}, "lookup_scale": 1.44,
    })
    assert r.status_code == 200

    with get_conn() as conn:
        beamer = live.player_payload(conn)
    assert beamer["lookup"]["kind"] == "monster" and beamer["lookup"]["id"] == monster["id"]
    assert beamer["lookup_scale"] == 1.44
    # The card only lies over what is shown: the title screen (on at the start) stays.
    assert beamer["title"] is True

    # Taking the card off keeps the size for the next one.
    assert client.patch("/map/api/settings", json={"lookup": None}).status_code == 200
    with get_conn() as conn:
        beamer = live.player_payload(conn)
    assert beamer["lookup"] is None and beamer["lookup_scale"] == 1.44
