"""Schnellzugriff: features found by their German name too, and their German texts on the card."""
from app import translate
from app.db import get_conn


def test_feature_found_and_shown_in_german(client):
    r = client.post("/api/options/races", json={
        "name": "Gem Dragonborn",
        "desc": "Gem dragonborn descend from gem dragons.",
        "data": {"traits": [{"name": "Breath Weapon", "desc": "You exhale destructive energy."},
                            {"name": "Darkvision", "desc": "You see in dim light."}]},
    })
    assert r.status_code == 200, r.text
    with get_conn() as conn:
        translate.store_lines(conn, [("Breath Weapon", "Odemwaffe"),
                                     ("You exhale destructive energy.", "Du atmest zerstörerische Energie aus.")])

    index = client.get("/map/api/lookup").json()
    breath = next(e for e in index if e.get("feature") == "Breath Weapon")
    assert breath["name"] == "Breath Weapon (Gem Dragonborn)"
    assert breath["name_de"] == "Odemwaffe (Gem Dragonborn)"
    # Without a translation there is no German name.
    assert "name_de" not in next(e for e in index if e.get("feature") == "Darkvision")

    card = client.get(f"/map/api/lookup/races/{breath['id']}", params={"feature": "Breath Weapon"}).json()
    assert card["name_de"] == "Odemwaffe (Gem Dragonborn)"
    assert card["desc_de"] == "Du atmest zerstörerische Energie aus."
    assert card["desc"] == "You exhale destructive energy."

    whole = client.get(f"/map/api/lookup/races/{breath['id']}").json()
    assert whole["data"]["traits"][0]["name_de"] == "Odemwaffe"
