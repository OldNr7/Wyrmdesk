"""Battlemap: the Quests tab of the Schnellzugriff (focus, status, the DM's notes), and the notes in the
Kampagnenbuch."""
from app.db import get_conn, get_settings


def _quest(client, campaign_id, name, **extra):
    r = client.post("/api/entries", json={"campaign_id": campaign_id, "type": "quest", "name": name, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_quests_focus_status_and_notes(client, public, campaign):
    cid = campaign["id"]
    giver = client.post("/api/entries", json={"campaign_id": cid, "type": "npc", "name": "Bürgermeister"}).json()
    quest = _quest(client, cid, "Die verschwundenen Holzfäller", parent_id=giver["id"], status="offen",
                   fields={"board": True, "reward": "50 GM"})
    other = client.post("/api/campaigns", json={"name": "Andere", "calendar": {"type": "none"}}).json()
    stranger = _quest(client, other["id"], "Fremde Quest")
    assert client.put("/map/api/campaign", json={"campaign_id": cid}).status_code == 200

    index = client.get("/map/api/lookup-quests").json()
    assert [(q["name"], q["status"], q["focus"], q["giver"]) for q in index] == [
        ("Die verschwundenen Holzfäller", "offen", False, "Bürgermeister")]
    assert client.get(f"/map/api/lookup-quests/{stranger['id']}").status_code == 404
    assert client.get(f"/map/api/lookup-quests/{giver['id']}").status_code == 404  # not a quest

    # Focus
    r = client.patch(f"/map/api/lookup-quests/{quest['id']}", json={"focus": True})
    assert r.status_code == 200 and r.json()["focus"] is True
    assert client.get(f"/api/entries/{quest['id']}").json()["focus"] is True

    # Status: the quest board on the beamer gets its stamp.
    assert client.post("/api/board", json={"campaign_id": cid}).status_code == 200
    assert client.patch(f"/map/api/lookup-quests/{quest['id']}", json={"status": "unsinn"}).status_code == 422
    assert client.patch(f"/map/api/lookup-quests/{quest['id']}", json={"status": "erledigt"}).status_code == 200
    with get_conn() as conn:
        note = get_settings(conn)["handout"]["board"]["notes"][0]
    assert note["id"] == quest["id"] and note["stamp"]

    # Notes from the battlemap, read and changed in the Kampagnenbuch.
    assert client.post(f"/map/api/lookup-quests/{quest['id']}/notes", json={"text": "  "}).status_code == 422
    log = client.post(f"/map/api/lookup-quests/{quest['id']}/notes", json={"text": "Spur am Fluss gefunden"}).json()
    log = client.post(f"/map/api/lookup-quests/{quest['id']}/notes", json={"text": "Wolf erschlagen"}).json()
    assert [n["text"] for n in log] == ["Spur am Fluss gefunden", "Wolf erschlagen"]
    assert all(n["d"] and n["t"] for n in log)
    first, second = log

    # Saving the quest in the Kampagnenbuch (fields as a whole) leaves the notes and the focus alone.
    assert client.patch(f"/api/entries/{quest['id']}", json={"fields": {"board": True}}).status_code == 200
    entry = client.get(f"/api/entries/{quest['id']}").json()
    assert [n["text"] for n in entry["dm_log"]] == ["Spur am Fluss gefunden", "Wolf erschlagen"]
    assert entry["focus"] is True

    log = client.patch(f"/api/entries/{quest['id']}/dm-log/{first['id']}", json={"text": "Spur am Mühlbach"}).json()
    assert log[0]["text"] == "Spur am Mühlbach"
    log = client.delete(f"/map/api/lookup-quests/{quest['id']}/notes/{second['id']}").json()
    assert [n["text"] for n in log] == ["Spur am Mühlbach"]
    assert client.delete(f"/api/entries/{quest['id']}/dm-log/{second['id']}").status_code == 404

    # Never on the beamer side.
    assert public.get("/beamer/api/lookup-quests").status_code == 404
    assert public.get(f"/beamer/api/lookup-quests/{quest['id']}").status_code == 404


def test_template_reset_clears_focus_and_notes(client, campaign):
    cid = campaign["id"]
    quest = _quest(client, cid, "Der Drache")
    assert client.put(f"/api/entries/{quest['id']}/focus", json={"focus": True}).status_code == 200
    assert client.post(f"/api/entries/{quest['id']}/dm-log", json={"text": "Gruppe ist geflohen"}).status_code == 200

    template = client.post(f"/api/campaigns/{cid}/templates", json={"name": "Vorlage"}).json()
    for reset, focus, notes in ((True, False, []), (False, True, ["Gruppe ist geflohen"])):
        new = client.post(f"/api/templates/{template['id']}/campaigns", json={"name": f"Neu {reset}", "reset": reset}).json()
        new_id = new.get("id") or new.get("campaign_id")
        assert client.put("/map/api/campaign", json={"campaign_id": new_id}).status_code == 200
        copy = next(q for q in client.get("/map/api/lookup-quests").json() if q["name"] == "Der Drache")
        detail = client.get(f"/map/api/lookup-quests/{copy['id']}").json()
        assert detail["focus"] is focus
        assert [n["text"] for n in detail["dm_log"]] == notes
