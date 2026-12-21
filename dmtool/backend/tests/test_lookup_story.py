"""Battlemap: the Story tab of the Schnellzugriff (NPCs, places, chapters, factions), DM only."""


def _entry(client, campaign_id, type_, name, **extra):
    r = client.post("/api/entries", json={"campaign_id": campaign_id, "type": type_, "name": name, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_story_lookup_of_the_open_campaign(client, public, campaign):
    cid = campaign["id"]
    town = _entry(client, cid, "place", "Phandalin", fields={"kind": "Dorf"})
    inn = _entry(client, cid, "place", "Steinhügel-Gasthaus", parent_id=town["id"])
    npc = _entry(client, cid, "npc", "Toblen", parent_id=inn["id"], body="Wirt, kennt [[Phandalin]].",
                 fields={"role": "Wirt", "attitude": "freundlich"})
    assert client.patch(f"/api/entries/{npc['id']}", json={"secrets": "Schuldet den Rotmänteln Geld."}).status_code == 200
    _entry(client, cid, "faction", "Rotmäntel")
    quest = _entry(client, cid, "quest", "Gundren finden")  # not a story type: stays out

    other = client.post("/api/campaigns", json={"name": "Andere", "calendar": {"type": "none"}}).json()
    stranger = _entry(client, other["id"], "npc", "Fremder")  # other campaign: stays out
    # A new campaign becomes the open one; the lookup follows the Kampagnenbuch's choice.
    assert client.put("/map/api/campaign", json={"campaign_id": cid}).status_code == 200

    names = {e["name"] for e in client.get("/map/api/lookup-story").json()}
    assert {"Phandalin", "Steinhügel-Gasthaus", "Toblen", "Rotmäntel"} <= names
    assert "Gundren finden" not in names and "Fremder" not in names
    index = client.get("/map/api/lookup-story").json()
    assert next(e for e in index if e["name"] == "Phandalin")["kind"] == "Dorf"

    detail = client.get(f"/map/api/lookup-story/{npc['id']}").json()
    assert detail["secrets"] == "Schuldet den Rotmänteln Geld."
    assert detail["parent"]["name"] == "Steinhügel-Gasthaus"
    assert detail["fields"]["role"] == "Wirt"

    town_detail = client.get(f"/map/api/lookup-story/{town['id']}").json()
    assert [c["name"] for c in town_detail["children"]] == ["Steinhügel-Gasthaus"]

    assert client.get(f"/map/api/lookup-story/{quest['id']}").status_code == 404
    assert client.get(f"/map/api/lookup-story/{stranger['id']}").status_code == 404

    # Never on the beamer side: the public app has no story route.
    assert public.get("/beamer/api/lookup-story").status_code == 404
    assert public.get(f"/beamer/api/lookup-story/{npc['id']}").status_code == 404
