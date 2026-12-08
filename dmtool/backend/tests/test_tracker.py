"""Combat tracker and the battlemap's link to it. A party member in a fight is the character itself."""
import asyncio

from conftest import make_character, make_monster

from app.battlemap import tracker as map_tracker


def new_encounter(client, campaign_id: int, name: str = "Orks in der Höhle") -> dict:
    r = client.post("/tracker/api/encounters", json={"campaign_id": campaign_id, "name": name})
    assert r.status_code == 200, r.text
    return r.json()


def add_monster(client, encounter_id: int, monster: dict, initiative: int | None = None) -> dict:
    r = client.post(f"/tracker/api/encounters/{encounter_id}/combatants",
                    json={"kind": "monster", "source": "custom", "ref": str(monster["id"]), "initiative": initiative})
    assert r.status_code == 200, r.text
    return r.json()


def fighter(encounter: dict, name: str) -> dict:
    return next(c for c in encounter["combatants"] if c["name"] == name)


def follow_tracker() -> dict:
    """What the battlemap's watcher (poll_forever) would take over on its next look."""
    new = asyncio.run(map_tracker._fetch())
    map_tracker.state.clear()
    map_tracker.state.update(new)
    return new


# ---------- encounters ----------

def test_new_encounter_starts_with_whole_party(client, campaign):
    make_character(client, campaign["id"], "Aria")
    make_character(client, campaign["id"], "Brom")
    enc = new_encounter(client, campaign["id"])
    assert sorted(c["name"] for c in enc["combatants"]) == ["Aria", "Brom"]
    assert all(c["source"] == "roster" for c in enc["combatants"])


def test_monster_from_bestiary_is_a_copy_with_cr(client, campaign):
    orc = make_monster(client, "Orc", max_hp=15, cr="1/2")
    enc = new_encounter(client, campaign["id"])
    add_monster(client, enc["id"], orc)
    enc = client.get(f"/tracker/api/encounters/{enc['id']}").json()
    o = fighter(enc, "Orc")
    assert (o["max_hp"], o["current_hp"], o["kind"]) == (15, 15, "monster")
    assert o["stat_block"]["challenge_rating"] == "1/2"


def test_encounter_list_is_lean_but_rates_difficulty(client, campaign):
    make_character(client, campaign["id"], stat_block={"level": 3, "notes": "lang" * 500})
    enc = new_encounter(client, campaign["id"])
    add_monster(client, enc["id"], make_monster(client, cr="2"))
    [listed] = client.get(f"/tracker/api/encounters?campaign_id={campaign['id']}").json()
    sheets = sorted((c["kind"], c["stat_block"]) for c in listed["combatants"])
    assert sheets == [("monster", {"challenge_rating": "2"}), ("pc", {"level": 3})]


def test_encounter_lists_are_per_campaign(client, campaign):
    other = client.post("/api/campaigns", json={"name": "Zweite", "calendar": {"type": "none"}}).json()
    new_encounter(client, campaign["id"], "Hier")
    new_encounter(client, other["id"], "Dort")
    names = [e["name"] for e in client.get(f"/tracker/api/encounters?campaign_id={campaign['id']}").json()]
    assert names == ["Hier"]


def test_campaign_book_and_battlemap_list_encounters(client, campaign):
    enc = new_encounter(client, campaign["id"])
    kb = client.get(f"/api/tracker/encounters?campaign_id={campaign['id']}").json()
    assert [e["id"] for e in kb["encounters"]] == [enc["id"]]
    groups = client.get("/map/api/tracker/encounters").json()
    assert groups == [{"id": campaign["id"], "name": "Testkampagne",
                       "encounters": [{"id": enc["id"], "name": enc["name"]}]}]


# ---------- turns ----------

def test_turns_follow_initiative_and_count_rounds(client, campaign):
    enc = new_encounter(client, campaign["id"])
    for name, init in (("Langsam", 5), ("Schnell", 18), ("Mittel", 12)):
        client.post(f"/tracker/api/encounters/{enc['id']}/combatants",
                    json={"kind": "monster", "name": name, "max_hp": 10, "ac": 10, "initiative": init})
    url = f"/tracker/api/encounters/{enc['id']}"
    state = client.post(f"{url}/start").json()
    assert [c["name"] for c in state["combatants"]] == ["Schnell", "Mittel", "Langsam"]

    def turn(s):
        return s["round"], next(c["name"] for c in s["combatants"] if c["id"] == s["current_combatant_id"])

    seen = [turn(state)]
    for _ in range(3):
        state = client.post(f"{url}/next-turn").json()
        seen.append(turn(state))
    assert seen == [(1, "Schnell"), (1, "Mittel"), (1, "Langsam"), (2, "Schnell")]

    state = client.post(f"{url}/prev-turn").json()
    assert state["round"] == 1
    assert state["current_combatant_id"] == fighter(state, "Langsam")["id"]


def test_start_heals_monsters_not_party(client, campaign):
    char = make_character(client, campaign["id"], max_hp=20)
    client.post(f"/api/characters/{char['id']}/hp", json={"damage": 6})
    enc = new_encounter(client, campaign["id"])
    o = add_monster(client, enc["id"], make_monster(client, max_hp=15))
    client.patch(f"/tracker/api/encounters/{enc['id']}/combatants/{o['id']}", json={"hp_delta": -9})
    state = client.post(f"/tracker/api/encounters/{enc['id']}/start").json()
    assert fighter(state, "Orc")["current_hp"] == 15
    assert fighter(state, "Aria")["current_hp"] == 14


# ---------- one character, everywhere ----------

def test_damage_in_tracker_is_the_characters_damage(client, campaign):
    char = make_character(client, campaign["id"], max_hp=24)
    first = new_encounter(client, campaign["id"], "Erster")
    second = new_encounter(client, campaign["id"], "Zweiter")
    nisha = fighter(first, "Aria")

    r = client.patch(f"/tracker/api/encounters/{first['id']}/combatants/{nisha['id']}", json={"hp_delta": -10})
    assert r.status_code == 200, r.text

    assert client.get(f"/api/characters/{char['id']}").json()["current_hp"] == 14
    again = client.get(f"/tracker/api/encounters/{second['id']}").json()
    assert fighter(again, "Aria")["current_hp"] == 14


def test_players_sheet_change_shows_in_tracker(client, public, campaign):
    char = make_character(client, campaign["id"], max_hp=24)
    enc = new_encounter(client, campaign["id"])
    rev = client.get("/tracker/api/remote/state").json()["characters_rev"]

    public.post(f"/api/player/characters/{char['id']}/hp", json={"damage": 4})

    assert fighter(client.get(f"/tracker/api/encounters/{enc['id']}").json(), "Aria")["current_hp"] == 20
    assert client.get("/tracker/api/remote/state").json()["characters_rev"] != rev


def test_deleted_character_stays_in_fight_as_manual(client, campaign):
    char = make_character(client, campaign["id"], max_hp=24, ac=17)
    client.post(f"/api/characters/{char['id']}/hp", json={"damage": 4})
    enc = new_encounter(client, campaign["id"])

    assert client.delete(f"/api/characters/{char['id']}").status_code == 200

    left = fighter(client.get(f"/tracker/api/encounters/{enc['id']}").json(), "Aria")
    assert left["source"] == "manual"
    assert (left["current_hp"], left["max_hp"], left["ac"]) == (20, 24, 17)


def test_hp_of_monster_stay_in_bounds(client, campaign):
    enc = new_encounter(client, campaign["id"])
    o = add_monster(client, enc["id"], make_monster(client, max_hp=15))
    url = f"/tracker/api/encounters/{enc['id']}/combatants/{o['id']}"
    assert client.patch(url, json={"hp_delta": -50}).json()["current_hp"] == 0
    assert client.patch(url, json={"hp_delta": 99}).json()["current_hp"] == 15


def test_delete_encounter_removes_combatants(client, campaign):
    enc = new_encounter(client, campaign["id"])
    add_monster(client, enc["id"], make_monster(client))
    client.delete(f"/tracker/api/encounters/{enc['id']}")
    assert client.get(f"/tracker/api/encounters/{enc['id']}").status_code == 404
    assert client.get(f"/tracker/api/encounters?campaign_id={campaign['id']}").json() == []


# ---------- battlemap and beamer ----------

def test_battlemap_follows_displayed_encounter(client, campaign):
    make_character(client, campaign["id"])
    enc = new_encounter(client, campaign["id"])
    add_monster(client, enc["id"], make_monster(client))
    client.put("/tracker/api/display/encounter", json={"encounter_id": enc["id"]})

    state = follow_tracker()
    assert state["encounter_id"] == enc["id"]
    assert sorted(c["name"] for c in state["combatants"]) == ["Aria", "Orc"]
    nisha = next(c for c in state["combatants"] if c["name"] == "Aria")
    assert nisha["character_id"] is not None


def test_tokens_from_tracker(client, campaign):
    make_character(client, campaign["id"])
    enc = new_encounter(client, campaign["id"])
    add_monster(client, enc["id"], make_monster(client))
    client.put("/tracker/api/display/encounter", json={"encounter_id": enc["id"]})
    follow_tracker()

    scene = client.post("/map/api/scenes", json={"name": "Höhle"}).json()
    r = client.post(f"/map/api/scenes/{scene['id']}/tokens/from-tracker")
    assert r.json() == {"added": 2}
    # Again: everyone has a token already.
    assert client.post(f"/map/api/scenes/{scene['id']}/tokens/from-tracker").json() == {"added": 0}
    tokens = client.get(f"/map/api/scenes/{scene['id']}").json()["tokens"]
    on_beamer = {t["name"]: t["on_player"] for t in tokens}
    assert on_beamer == {"Aria": 0, "Orc": 1}


def test_turn_from_battlemap_reaches_tracker(client, campaign):
    enc = new_encounter(client, campaign["id"])
    for name, init in (("A", 20), ("B", 10)):
        client.post(f"/tracker/api/encounters/{enc['id']}/combatants",
                    json={"kind": "monster", "name": name, "max_hp": 5, "ac": 10, "initiative": init})
    client.post(f"/tracker/api/encounters/{enc['id']}/start")
    client.put("/tracker/api/display/encounter", json={"encounter_id": enc["id"]})

    r = client.post("/map/api/tracker/turn/next")
    assert r.status_code == 200, r.text
    state = client.get(f"/tracker/api/encounters/{enc['id']}").json()
    assert state["current_combatant_id"] == fighter(state, "B")["id"]


def test_tracker_display_hides_monster_names_and_hp(client, public, campaign):
    """The players' display shows whose turn it is, but not what the monsters are or their exact HP."""
    enc = new_encounter(client, campaign["id"])
    add_monster(client, enc["id"], make_monster(client, "Grausiger Oger"))
    client.put("/tracker/api/display/encounter", json={"encounter_id": enc["id"]})
    r = public.get("/anzeige/tracker/api/display/state")
    assert r.status_code == 200, r.text
    [shown] = r.json()["combatants"]
    assert shown["kind"] == "monster"
    assert "Oger" not in r.text
    assert "current_hp" not in shown and "max_hp" not in shown
