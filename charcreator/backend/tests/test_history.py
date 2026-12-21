"""Verlauf, Rückgängig, Wiederherstellen (Etappe 5): character_revisions, already written by every save
(sync.py/player.py), read back for the player."""
from conftest import make_character
from test_sync_api import _headers, _sync_key

from app.db import get_conn, init_db


def test_history_lists_newest_first_with_a_summary(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    client.put(f"/api/k/{campaign['token']}/characters/{char['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 18})

    history = client.get(f"/api/k/{campaign['token']}/characters/{char['id']}/history").json()
    revs = [h["rev"] for h in history]
    assert revs == sorted(revs, reverse=True)
    assert history[0]["rev"] == 2
    assert "RK: 15 → 18" in history[0]["summary"]
    assert history[-1]["summary"] == ["Charakter erstellt"]
    assert all(h["author"] == "spieler" for h in history)


def test_save_response_shows_its_own_author_right_away(client, campaign):
    """last_author must reflect the save just made, not the one before it - otherwise the sheet's "Stand
    vom …, zuletzt geändert von …" note would show the wrong name for one render. The Kampagnenbuch's push
    is the only way to get a "kampagnenbuch" revision from the player side's own tests."""
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    key = _sync_key(client, campaign["id"])
    client.post(f"/api/sync/{campaign['token']}/push", headers=_headers(key),
               json={"sync_uid": char["sync_uid"], "base_rev": char["rev"],
                    "snapshot": {"name": char["name"], "max_hp": 24, "ac": 20, "initiative_bonus": 2,
                                "current_hp": 24, "temp_hp": 0}})
    assert client.get(f"/api/k/{campaign['token']}/characters/{char['id']}").json()["last_author"] == "kampagnenbuch"

    saved = client.put(f"/api/k/{campaign['token']}/characters/{char['id']}",
                       json={"name": char["name"], "max_hp": 24, "ac": 22}).json()
    assert saved["last_author"] == "spieler"


def test_revision_is_read_only_old_sheet(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    client.put(f"/api/k/{campaign['token']}/characters/{char['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 18})

    old = client.get(f"/api/k/{campaign['token']}/characters/{char['id']}/revisions/1").json()
    assert old["ac"] == 15
    assert old["last_author"] == "spieler"
    assert old["created_at"]
    current = client.get(f"/api/k/{campaign['token']}/characters/{char['id']}").json()
    assert current["ac"] == 18  # the read of an old revision changed nothing
    assert current["last_author"] == "spieler"


def test_unknown_revision_is_404(client, campaign):
    char = make_character(client, campaign["token"])
    r = client.get(f"/api/k/{campaign['token']}/characters/{char['id']}/revisions/99")
    assert r.status_code == 404


def test_restore_creates_a_new_version_instead_of_rewriting_history(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    client.put(f"/api/k/{campaign['token']}/characters/{char['id']}",
              json={"name": char["name"], "max_hp": 24, "ac": 18})

    r = client.post(f"/api/k/{campaign['token']}/characters/{char['id']}/restore", json={"rev": 1})
    assert r.status_code == 200, r.text
    restored = r.json()
    assert restored["ac"] == 15
    assert restored["rev"] == 3  # a new version, rev 2 (ac=18) still exists

    history = client.get(f"/api/k/{campaign['token']}/characters/{char['id']}/history").json()
    assert [h["rev"] for h in history] == [3, 2, 1]
    assert client.get(f"/api/k/{campaign['token']}/characters/{char['id']}/revisions/2").json()["ac"] == 18


def test_undo_is_restoring_the_previous_revision(client, campaign):
    """"Letzte Änderung rückgängig" has no route of its own - the sheet already knows its current rev."""
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    saved = client.put(f"/api/k/{campaign['token']}/characters/{char['id']}",
                       json={"name": char["name"], "max_hp": 24, "ac": 18}).json()

    r = client.post(f"/api/k/{campaign['token']}/characters/{char['id']}/restore",
                    json={"rev": saved["rev"] - 1})
    assert r.json()["ac"] == 15


def test_restore_is_refused_when_a_newer_version_came_in(client, campaign):
    """The warning about the Spielleiter's changes rests on the history the player saw."""
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    url = f"/api/k/{campaign['token']}/characters/{char['id']}"
    seen = client.put(url, json={"name": char["name"], "max_hp": 24, "ac": 18}).json()["rev"]
    client.put(url, json={"name": char["name"], "max_hp": 24, "ac": 19})
    r = client.post(f"{url}/restore", json={"rev": 1, "base_rev": seen})
    assert r.status_code == 409
    assert client.get(url).json()["ac"] == 19
    assert client.post(f"{url}/restore", json={"rev": 1, "base_rev": seen + 1}).status_code == 200


def test_characters_from_before_the_sync_get_a_first_version(client, campaign):
    """rev 0 and no revision: the Kampagnenbuch could neither import nor merge them."""
    char = make_character(client, campaign["token"])
    with get_conn() as conn:
        conn.execute("UPDATE characters SET rev = 0")
        conn.execute("DELETE FROM character_revisions")
    init_db()
    init_db()
    history = client.get(f"/api/k/{campaign['token']}/characters/{char['id']}/history").json()
    assert [h["rev"] for h in history] == [1]


# ---------- snapshots, comparing, partial restore, thinning out (Etappe 7) ----------

def _url(campaign, char, rest=""):
    return f"/api/k/{campaign['token']}/characters/{char['id']}{rest}"


def _save(client, campaign, char, **values):
    body = {"name": char["name"], "max_hp": 24, "ac": 15, "initiative_bonus": 2, **values}
    r = client.put(_url(campaign, char), json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_snapshot_names_the_current_version(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    assert client.post(_url(campaign, char, "/snapshot"), json={"label": "  "}).status_code == 400
    assert client.post(_url(campaign, char, "/snapshot"), json={"label": "vor dem Versuch"}).status_code == 200
    _save(client, campaign, char, ac=18)
    history = client.get(_url(campaign, char, "/history")).json()
    assert [(h["rev"], h["label"], h["label_by"]) for h in history] == [(2, None, None), (1, "vor dem Versuch", "spieler")]


def test_compare_groups_the_differences_by_area(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    _save(client, campaign, char, stat_block={"level": 5, "spell_list": [{"id": 1, "name": "Feuerball"}], "ideals": "Mut"})
    areas = client.get(_url(campaign, char, "/compare/1")).json()
    assert {a["key"] for a in areas} == {"sheet", "spells", "person"}
    spells = next(a for a in areas if a["key"] == "spells")
    assert spells["fields"] == ["stat_block.spell_list"]
    assert spells["changes"] == ["Zauber: -Feuerball"]  # what restoring it would do


def test_restore_only_some_fields(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    _save(client, campaign, char, ac=18, stat_block={"level": 5, "ideals": "Mut"})
    r = client.post(_url(campaign, char, "/restore"), json={"rev": 1, "fields": ["stat_block.ideals"]})
    assert r.status_code == 200, r.text
    now = r.json()
    assert (now["ac"], now["stat_block"].get("level"), now["stat_block"].get("ideals")) == (18, 5, None)


def test_play_state_clicks_are_one_entry(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    for used in (1, 2, 3):
        assert client.put(_url(campaign, char, "/play-state"), json={"play_state": {"hd_used": used}}).status_code == 200
    history = client.get(_url(campaign, char, "/history")).json()
    assert [(h["rev"], h["count"], h["previous_rev"]) for h in history] == [(4, 3, 3), (1, 1, None)]
    # A snapshot stays visible: what comes after it is a new entry.
    client.post(_url(campaign, char, "/snapshot"), json={"label": "Rast"})
    client.put(_url(campaign, char, "/play-state"), json={"play_state": {"hd_used": 0}})
    history = client.get(_url(campaign, char, "/history")).json()
    assert [(h["rev"], h["label"]) for h in history] == [(5, None), (4, "Rast"), (1, None)]


def test_old_versions_are_thinned_out(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    for ac in range(16, 24):
        _save(client, campaign, char, ac=ac)  # rev 2 to 9
    with get_conn() as conn:
        conn.execute("UPDATE character_revisions SET created_at = '2020-01-01T10:00:00' WHERE rev <= 4")
        conn.execute("UPDATE character_revisions SET created_at = '2020-01-02T10:00:00' WHERE rev BETWEEN 5 AND 7")
        conn.execute("UPDATE character_revisions SET label = 'Schnappschuss' WHERE rev = 5")
    _save(client, campaign, char, ac=10)
    with get_conn() as conn:
        revs = [r[0] for r in conn.execute("SELECT rev FROM character_revisions ORDER BY rev")]
    assert revs == [1, 4, 5, 7, 8, 9, 10]  # the first, the last of each day, snapshots, everything recent


def test_kampagnenbuch_snapshot_finds_its_version_or_adds_it(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    key = _sync_key(client, campaign["id"])
    sync = f"/api/sync/{campaign['token']}"
    [first] = client.get(f"{sync}/characters?uids={char['sync_uid']}", headers=_headers(key)).json()
    _save(client, campaign, char, ac=18)

    def snapshot(label, state):
        r = client.post(f"{sync}/snapshot", headers=_headers(key),
                        json={"sync_uid": char["sync_uid"], "label": label, "snapshot": state})
        assert r.status_code == 200, r.text
        return r.json()

    assert snapshot("Nach Session 1", first["snapshot"]) == {"rev": 2, "base_rev": 2, "labelled": 1}
    # A state that never got here (the session ended offline): added, and the current one stays the newest.
    assert snapshot("Nach Session 2", {**first["snapshot"], "ac": 99}) == {"rev": 4, "base_rev": 2, "labelled": 3}
    assert client.get(_url(campaign, char)).json()["ac"] == 18
    history = client.get(f"{sync}/history?uid={char['sync_uid']}", headers=_headers(key)).json()
    assert [(h["rev"], h["label"]) for h in history] == [(4, None), (3, "Nach Session 2"), (2, None), (1, "Nach Session 1")]
    areas = client.get(f"{sync}/compare?uid={char['sync_uid']}&rev=3", headers=_headers(key)).json()
    assert [a["changes"] for a in areas] == [["RK: 18 → 99"]]
    assert client.get(f"{sync}/history?uid={char['sync_uid']}").status_code == 401


def test_history_names_a_changed_picture(client, campaign):
    char = make_character(client, campaign["token"], max_hp=24, ac=15)
    client.post(_url(campaign, char, "/avatar?filename=a.png"), content=b"\x89PNG picture")
    _save(client, campaign, char)
    assert any("Bild geändert" in h["summary"] for h in client.get(_url(campaign, char, "/history")).json())
