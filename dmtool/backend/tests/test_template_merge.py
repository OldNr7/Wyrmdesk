"""A template's entries into a campaign that exists (templates.merge_into): new ones come along, a name the
campaign has already is not created twice, and on request takes the template's texts while the play stays."""
import json

from app.db import get_conn


def _entry(client, cid, type_, name, **extra):
    r = client.post("/api/entries", json={"campaign_id": cid, "type": type_, "name": name, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _quest_template(client) -> dict:
    """A small quest in a campaign of its own, saved as a template and passed through a file like one from
    elsewhere."""
    src = client.post("/api/campaigns", json={"name": "Quelle", "calendar": {"type": "none"}}).json()["id"]
    town = _entry(client, src, "place", "Phandalin", fields={"kind": "Dorf"}, body="Text der Vorlage")
    farm = _entry(client, src, "place", "Aschhof", fields={"kind": "Gebäude"}, parent_id=town["id"])
    hilda = _entry(client, src, "npc", "Hilda Stein", status="lebt", parent_id=farm["id"],
                   body="Neu: [[Aschhof]]", fields={"role": "Bäuerin"})
    _entry(client, src, "quest", "Der Vermisste", status="offen", parent_id=hilda["id"])
    _entry(client, src, "item", "Halskette", parent_id=hilda["id"])
    client.post("/api/sessions", json={"campaign_id": src, "title": "Erste Session"})
    tpl = client.post(f"/api/campaigns/{src}/templates", json={"name": "Quest"}).json()
    data = client.get(f"/api/templates/{tpl['id']}/export").content
    return client.post("/api/templates/import", content=data).json()


def _rows(cid) -> dict:
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM entries WHERE campaign_id = ?", (cid,))]
    by_id = {r["id"]: r for r in rows}
    # Every campaign has its "Kapitel 0: Einleitung" (db.py); it is left out here.
    return {r["name"]: {**r, "parent": by_id.get(r["parent_id"], {}).get("name")} for r in rows if r["type"] != "location"}


def test_plan_shows_new_existing_and_conflicts_without_writing(client, campaign):
    tpl = _quest_template(client)
    cid = campaign["id"]
    _entry(client, cid, "place", "Phandalin")
    _entry(client, cid, "npc", "Halskette")  # same name, other type
    before = _rows(cid)

    plan = client.get(f"/api/templates/{tpl['id']}/merge?campaign_id={cid}").json()

    assert {i["name"] for i in plan["new"]} == {"Aschhof", "Hilda Stein", "Der Vermisste"}
    assert [i["name"] for i in plan["existing"]] == ["Phandalin"]
    assert plan["conflicts"] == [{"type": "item", "name": "Halskette", "existing_type": "npc"}]
    assert plan["not_merged"].get("sessions") == 1
    assert _rows(cid).keys() == before.keys()


def test_merge_adds_entries_and_points_at_the_campaigns_own(client, campaign):
    tpl = _quest_template(client)
    cid = campaign["id"]
    mine = _entry(client, cid, "place", "Phandalin", body="Mein Text")
    _entry(client, cid, "npc", "Halskette")

    r = client.post(f"/api/templates/{tpl['id']}/merge", json={"campaign_id": cid})
    assert r.status_code == 200, r.text
    assert (r.json()["created"], r.json()["updated"]) == (3, 0)

    rows = _rows(cid)
    assert sorted(rows) == ["Aschhof", "Der Vermisste", "Halskette", "Hilda Stein", "Phandalin"]
    assert rows["Phandalin"]["id"] == mine["id"] and rows["Phandalin"]["body"] == "Mein Text"
    assert rows["Aschhof"]["parent"] == "Phandalin"
    assert rows["Hilda Stein"]["parent"] == "Aschhof" and rows["Hilda Stein"]["body"] == "Neu: [[Aschhof]]"
    assert rows["Der Vermisste"]["parent"] == "Hilda Stein"
    assert rows["Halskette"]["type"] == "npc" and rows["Halskette"]["parent_id"] is None
    assert all(r["known"] == 0 for n, r in rows.items() if n != "Phandalin")
    with get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM sessions WHERE campaign_id = ?", (cid,)).fetchone()[0] == 0


def test_update_existing_takes_texts_and_keeps_the_play(client, campaign):
    tpl = _quest_template(client)
    cid = campaign["id"]
    hilda = _entry(client, cid, "npc", "Hilda Stein", status="tot", body="Alt", fields={"role": "alt", "note": "meins"})
    client.patch(f"/api/entries/{hilda['id']}", json={"known": True})
    with get_conn() as conn:
        conn.execute("UPDATE entries SET dm_log = ? WHERE id = ?", (json.dumps([{"id": 1, "text": "Spielnotiz"}]), hilda["id"]))

    plain = client.post(f"/api/templates/{tpl['id']}/merge", json={"campaign_id": cid}).json()
    assert plain["updated"] == 0 and _rows(cid)["Hilda Stein"]["body"] == "Alt"

    again = client.post(f"/api/templates/{tpl['id']}/merge", json={"campaign_id": cid, "update_existing": True}).json()
    assert again["created"] == 0 and again["updated"] == 3

    row = _rows(cid)["Hilda Stein"]
    assert row["id"] == hilda["id"] and row["body"] == "Neu: [[Aschhof]]"
    assert json.loads(row["fields"]) == {"role": "Bäuerin", "note": "meins"}
    assert row["status"] == "tot" and row["known"] == 1 and "Spielnotiz" in row["dm_log"]
    assert row["parent"] == "Aschhof"
    assert len(_rows(cid)) == 5


def test_merge_into_unknown_campaign(client):
    tpl = _quest_template(client)
    r = client.post(f"/api/templates/{tpl['id']}/merge", json={"campaign_id": 9999})
    assert r.status_code == 404


def _intro(cid) -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM entries WHERE campaign_id = ? AND type = 'location'", (cid,))]


def test_intro_chapter_goes_to_the_campaigns_own(client, campaign):
    src = client.post("/api/campaigns", json={"name": "Quelle", "calendar": {"type": "none"}}).json()["id"]
    tpl = client.post(f"/api/campaigns/{src}/templates", json={"name": "Leer"}).json()
    cid = campaign["id"]
    [mine] = _intro(cid)
    client.patch(f"/api/entries/{mine['id']}", json={"name": "Introduction", "body": "Mein Vorwort"})

    # An empty intro has nothing to give: not listed, and the campaign's text stays even when updating.
    plan = client.get(f"/api/templates/{tpl['id']}/merge?campaign_id={cid}").json()
    assert plan["new"] == [] and plan["existing"] == []
    client.post(f"/api/templates/{tpl['id']}/merge", json={"campaign_id": cid, "update_existing": True})
    assert [(r["name"], r["body"]) for r in _intro(cid)] == [("Introduction", "Mein Vorwort")]

    # One with a text goes into the campaign's intro, whatever it is called, never a second one.
    [theirs] = _intro(src)
    client.patch(f"/api/entries/{theirs['id']}", json={"body": "Vorwort der Vorlage"})
    tpl = client.post(f"/api/campaigns/{src}/templates", json={"name": "Mit Vorwort"}).json()
    res = client.post(f"/api/templates/{tpl['id']}/merge", json={"campaign_id": cid, "update_existing": True}).json()
    assert res["existing"] == [{"type": "location", "name": "Introduction"}] and res["updated"] == 1
    [row] = _intro(cid)
    assert row["id"] == mine["id"] and row["body"] == "Vorwort der Vorlage"
    assert json.loads(row["fields"])["intro"] is True
