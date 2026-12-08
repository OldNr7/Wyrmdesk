"""The ways the parts reach each other: the tracker's /kb/… for its pages, the battlemap's actions on the
tracker, pictures and scripts of one part served by another."""
import asyncio

from conftest import make_character, make_monster

from app.battlemap import tracker as map_tracker
from app.combat import db as combat_db
from app.db import UPLOAD_DIR


def shown_encounter(client, campaign_id: int, fighters: list[tuple[str, int]]) -> dict:
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign_id, "name": "Kampf"}).json()
    for name, init in fighters:
        client.post(f"/tracker/api/encounters/{enc['id']}/combatants",
                    json={"kind": "monster", "name": name, "max_hp": 10, "ac": 12, "initiative": init})
    client.put("/tracker/api/display/encounter", json={"encounter_id": enc["id"]})
    new = asyncio.run(map_tracker._fetch())
    map_tracker.state.clear()
    map_tracker.state.update(new)
    return client.get(f"/tracker/api/encounters/{enc['id']}").json()


def by_name(enc: dict, name: str) -> dict:
    return next(c for c in enc["combatants"] if c["name"] == name)


# ---------- Kampagnenbuch settings as the other parts see them ----------

def test_campaign_book_knows_the_tracker(client, campaign):
    assert client.get("/api/campaigns").json()["tracker_ok"] is True
    assert client.get("/api/settings").json()["tracker_configured"] is True


def test_campaign_book_puts_encounter_on_display(client, campaign):
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": "Kampf"}).json()
    assert client.put("/api/tracker/display", json={"encounter_id": enc["id"]}).status_code == 200
    assert client.get(f"/api/tracker/encounters?campaign_id={campaign['id']}").json()["display_encounter_id"] == enc["id"]
    assert client.get("/tracker/api/display/encounter").json()["encounter_id"] == enc["id"]


# ---------- the tracker's pages reach the Kampagnenbuch under /tracker/kb/ ----------

def test_tracker_pages_read_campaign_book(client, campaign):
    make_character(client, campaign["id"])
    make_monster(client, "Orc")
    assert [c["name"] for c in client.get(f"/tracker/kb/api/characters?campaign_id={campaign['id']}").json()] == ["Aria"]
    assert [m["name"] for m in client.get("/tracker/kb/api/monsters/custom").json()] == ["Orc"]
    assert client.get("/tracker/kb/shared/charsheet.js").status_code == 200


def test_tracker_pages_write_campaign_book(client, campaign):
    r = client.post("/tracker/kb/api/campaigns", json={"name": "Vom Tracker", "calendar": {"type": "none"}})
    assert r.status_code == 200, r.text
    assert "Vom Tracker" in [c["name"] for c in client.get("/api/campaigns").json()["campaigns"]]
    assert client.patch("/tracker/kb/api/settings", json={"campaign_id": r.json()["id"]}).status_code == 200
    assert client.get("/api/settings").json()["campaign_id"] == r.json()["id"]


def test_tracker_pages_get_errors_of_campaign_book(client, campaign):
    assert client.get("/tracker/kb/api/characters/999").status_code == 404


# ---------- the tracker reads the bestiary ----------

def test_unknown_bestiary_monster(client, campaign):
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": "Kampf"}).json()
    r = client.post(f"/tracker/api/encounters/{enc['id']}/combatants",
                    json={"kind": "monster", "source": "custom", "ref": "999"})
    assert r.status_code == 404


def test_monster_with_own_values_over_bestiary(client, campaign):
    orc = make_monster(client, "Orc", max_hp=15)
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": "Kampf"}).json()
    r = client.post(f"/tracker/api/encounters/{enc['id']}/combatants",
                    json={"kind": "monster", "source": "custom", "ref": str(orc["id"]), "name": "Orc-Häuptling",
                          "max_hp": 40})
    assert (r.json()["name"], r.json()["max_hp"], r.json()["ref_id"]) == ("Orc-Häuptling", 40, orc["id"])


# ---------- the battlemap works the tracker's shown encounter ----------

def test_battlemap_needs_shown_encounter(client, campaign):
    map_tracker.state.update(encounter_id=None)
    assert client.post("/map/api/tracker/start").status_code == 409


def test_battlemap_starts_resets_and_turns(client, campaign):
    enc = shown_encounter(client, campaign["id"], [("A", 20), ("B", 10)])
    r = client.post("/map/api/tracker/start")
    assert r.status_code == 200, r.text
    assert r.json()["current_combatant_id"] == by_name(enc, "A")["id"]

    r = client.post("/map/api/tracker/turn/next")
    assert r.status_code == 200, r.text
    assert r.json()["current"] == "B"
    assert client.post("/map/api/tracker/turn/prev").json()["current"] == "A"
    assert client.post("/map/api/tracker/turn/roll-initiative").status_code == 200
    assert client.post("/map/api/tracker/turn/weiss-nicht").status_code == 404

    client.post("/map/api/tracker/turn/next")
    r = client.post("/map/api/tracker/reset")
    assert r.status_code == 200
    assert r.json()["round"] == 1


def test_battlemap_switches_shown_encounter(client, campaign):
    shown_encounter(client, campaign["id"], [("A", 1)])
    other = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": "Anderer"}).json()
    r = client.put("/map/api/tracker/encounter", json={"encounter_id": other["id"]})
    assert r.status_code == 200, r.text
    assert client.get("/tracker/api/display/encounter").json()["encounter_id"] == other["id"]
    assert client.put("/map/api/tracker/encounter", json={"encounter_id": 999}).status_code == 404


def test_deleted_shown_encounter_is_none(client, campaign):
    """The encounter on the display deleted (alone or with its campaign): nothing shown, the battlemap
    still reaches the tracker instead of reporting it unreachable."""
    enc = shown_encounter(client, campaign["id"], [("Orc", 12)])
    client.delete(f"/tracker/api/encounters/{enc['id']}")
    assert client.get("/tracker/api/display/encounter").json()["encounter_id"] is None
    fetched = asyncio.run(map_tracker._fetch())
    assert fetched["ok"] and fetched["encounter_id"] is None

    other = client.post("/api/campaigns", json={"name": "Zweite", "calendar": {"type": "none"}}).json()
    shown_encounter(client, other["id"], [("Goblin", 8)])
    assert client.delete(f"/api/campaigns/{other['id']}").status_code == 200
    fetched = asyncio.run(map_tracker._fetch())
    assert fetched["ok"] and fetched["encounter_id"] is None


def test_battlemap_changes_combatant(client, campaign):
    enc = shown_encounter(client, campaign["id"], [("A", 5)])
    a = by_name(enc, "A")
    r = client.patch(f"/map/api/tracker/combatants/{a['id']}", json={"hp_delta": -4, "is_hidden": True})
    assert r.status_code == 200, r.text
    after = by_name(client.get(f"/tracker/api/encounters/{enc['id']}").json(), "A")
    assert (after["current_hp"], after["is_hidden"]) == (6, 1)


def test_battlemap_damage_to_party_member_is_characters(client, campaign):
    char = make_character(client, campaign["id"], max_hp=24)
    enc = shown_encounter(client, campaign["id"], [])
    aria = by_name(enc, "Aria")
    client.patch(f"/map/api/tracker/combatants/{aria['id']}", json={"hp_delta": -5})
    assert client.get(f"/api/characters/{char['id']}").json()["current_hp"] == 19


def test_battlemap_stats_window_with_spells(client, campaign):
    client.post("/api/spells/custom", json={"name": "Fire Bolt", "level_int": 0, "desc": "A mote of fire."})
    mage = client.post("/api/monsters/custom", json={
        "name": "Mage", "max_hp": 40, "ac": 12, "challenge_rating": "6",
        "stat_block": {"spellcasting": "Cantrips (at will): fire bolt"}}).json()
    enc = shown_encounter(client, campaign["id"], [])
    client.post(f"/tracker/api/encounters/{enc['id']}/combatants",
                json={"kind": "monster", "source": "custom", "ref": str(mage["id"])})
    enc = client.get(f"/tracker/api/encounters/{enc['id']}").json()
    r = client.get(f"/map/api/tracker/combatants/{by_name(enc, 'Mage')['id']}")
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Mage"
    assert isinstance(r.json()["spells"], list)
    assert client.get("/map/api/tracker/combatants/999").status_code == 404


def test_battlemap_spell_search(client, campaign):
    client.post("/api/spells/custom", json={"name": "Fireball", "level_int": 3,
                                            "desc": "Each creature in a 20-foot-radius sphere ..."})
    r = client.get("/map/api/spells?q=fire")
    assert r.status_code == 200, r.text
    assert [s["name"] for s in r.json()] == ["Fireball"]


def test_battlemap_lists_campaigns_and_encounters(client, campaign):
    enc = client.post("/tracker/api/encounters", json={"campaign_id": campaign["id"], "name": "Kampf"}).json()
    assert client.get("/map/api/tracker/encounters").json()[0]["encounters"] == [{"id": enc["id"], "name": "Kampf"}]


# ---------- pictures and scripts of one part, served by another ----------

def test_pictures_across_parts(client, public):
    (UPLOAD_DIR / "portrait.png").write_bytes(b"\x89PNG portrait")
    (combat_db.AVATAR_DIR / "alt.png").write_bytes(b"\x89PNG alt")
    try:
        for c, path, body in ((client, "/map/kb/uploads/portrait.png", b"portrait"),
                              (public, "/beamer/kb/uploads/portrait.png", b"portrait"),
                              (client, "/map/tracker/avatars/alt.png", b"alt"),
                              (public, "/beamer/tracker/avatars/alt.png", b"alt"),
                              (public, "/tracker/avatars/alt.png", b"alt"),
                              (client, "/tracker/avatars/alt.png", b"alt")):
            r = c.get(path)
            assert r.status_code == 200, path
            assert body in r.content, path
        assert client.get("/map/kb/uploads/fehlt.png").status_code == 404
        assert client.get("/map/tracker/avatars/fehlt.png").status_code == 404
    finally:
        (UPLOAD_DIR / "portrait.png").unlink(missing_ok=True)
        (combat_db.AVATAR_DIR / "alt.png").unlink(missing_ok=True)


def test_tracker_scripts_for_battlemap(client, public):
    assert client.get("/map/tracker/shared/conditions.js").status_code == 200
    assert public.get("/beamer/tracker/shared/conditions.js").status_code == 200
    assert client.get("/map/tracker/shared/fehlt.js").status_code == 404
