"""Battlemap: the compass on the beamer (where north is per scene, its corner for all)."""

import json

from app.battlemap import live
from app.battlemap.db import get_conn


def test_compass_per_scene_and_on_the_beamer(client, campaign):
    scene = client.post("/map/api/scenes", json={"name": "Wald"}).json()
    assert scene["compass"] == 0 and scene["north"] == 0

    assert client.patch(f"/map/api/scenes/{scene['id']}", json={"compass": True, "north": -90}).status_code == 200
    scene = client.get(f"/map/api/scenes/{scene['id']}").json()
    assert scene["compass"] == 1 and scene["north"] == 270

    assert client.get("/map/api/settings").json()["compass_corner"] == "tr"
    assert client.patch("/map/api/settings", json={"compass_corner": "mitte"}).status_code == 422
    assert client.patch("/map/api/settings", json={"compass_corner": "bl", "active_scene_id": scene["id"]}).status_code == 200

    with get_conn() as conn:
        beamer = live.player_payload(conn)
    assert beamer["compass_corner"] == "bl"
    assert beamer["scene"]["compass"] == 1 and beamer["scene"]["north"] == 270


# 1×1 PNG, enough for a map picture.
PNG_1PX = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA"
           "60e6kgAAAABJRU5ErkJggg==")


def test_north_from_wyrmforge_turns_the_wind(client, campaign):
    uvtt = {
        "format": 0.3, "image": PNG_1PX,
        "resolution": {"map_origin": {"x": 0, "y": 0}, "map_size": {"x": 4, "y": 3}, "pixels_per_grid": 70},
        "wyrmforge": {"version": 7, "north": 90, "weather": {"rain": 0.5, "windFrom": 0, "wind": 0.3}},
    }
    r = client.post("/map/api/scenes/import-uvtt?filename=Wald.uvtt", content=json.dumps(uvtt))
    assert r.status_code == 200, r.text
    scene_id = r.json()["id"]
    assert client.get(f"/map/api/scenes/{scene_id}").json()["north"] == 90

    with get_conn() as conn:
        scene = live.scene_detail(conn, scene_id)
    # Wind from the north, and north is on the right of the map: it blows in from the right.
    assert live.weather_payload(scene)["windFrom"] == 90
