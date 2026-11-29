"""Tokens and the tracker's encounters.

A token is linked to one combatant. The party is a new set of combatants in every encounter, so a
party member's token remembers the character behind it (character_id) and is handed over to that
character's combatant whenever the tracker shows another encounter. It keeps its place on the map.

A monster's token remembers its encounter (encounter_id). So the fights of a big map can be set up
ahead: the tokens of an encounter the tracker does not show stay off the beamer (live.player_payload)
and faint for the DM, until that encounter comes up.
"""
import sqlite3

from . import tracker


def link_fields(conn, combatant_id: int | None) -> dict:
    """What a token linked to this combatant remembers besides the link itself."""
    fields = {"character_id": None, "encounter_id": None}
    if combatant_id is None:
        return fields
    try:
        row = conn.execute("SELECT encounter_id, kind, source, ref_id FROM combatants WHERE id = ?",
                           (combatant_id,)).fetchone()
    except sqlite3.OperationalError:  # no tracker tables
        return fields
    if row is None:
        return fields
    if row["kind"] == "pc":
        # Party members belong to no single fight; only those from the Kampagnenbuch can follow.
        if row["source"] == "roster":
            fields["character_id"] = row["ref_id"]
    else:
        fields["encounter_id"] = row["encounter_id"]
    return fields


def _backfill(conn) -> None:
    """Tokens linked before tokens remembered their character or encounter."""
    rows = conn.execute(
        "SELECT id, combatant_id FROM tokens "
        "WHERE combatant_id IS NOT NULL AND character_id IS NULL AND encounter_id IS NULL").fetchall()
    for row in rows:
        fields = link_fields(conn, row["combatant_id"])
        if fields["character_id"] is not None or fields["encounter_id"] is not None:
            conn.execute("UPDATE tokens SET character_id = ?, encounter_id = ? WHERE id = ?",
                         (fields["character_id"], fields["encounter_id"], row["id"]))


def prepared(token: dict) -> bool:
    """A monster of another encounter than the one the tracker shows: set up, not yet in play."""
    return token.get("encounter_id") is not None and token["encounter_id"] != tracker.state.get("encounter_id")


def follow_encounter(conn) -> set[int]:
    """Hand the party's tokens over to the encounter the tracker shows; returns the scenes changed."""
    state = tracker.state
    if not state.get("ok"):
        return set()
    _backfill(conn)
    if state.get("encounter_id") is None:
        return set()
    combatants = state["combatants"]
    current = {c["id"] for c in combatants}
    by_character = {c["character_id"]: c for c in combatants if c["kind"] == "pc" and c.get("character_id")}
    if not by_character:
        return set()
    tokens = conn.execute(
        "SELECT id, scene_id, combatant_id, character_id FROM tokens WHERE character_id IS NOT NULL").fetchall()
    # One token per combatant and scene: a party member already standing here is left alone.
    taken = {(t["scene_id"], t["combatant_id"]) for t in tokens if t["combatant_id"] in current}
    changed = set()
    for t in tokens:
        c = by_character.get(t["character_id"])
        if c is None or t["combatant_id"] == c["id"] or (t["scene_id"], c["id"]) in taken:
            continue
        conn.execute("UPDATE tokens SET combatant_id = ? WHERE id = ?", (c["id"], t["id"]))
        taken.add((t["scene_id"], c["id"]))
        changed.add(t["scene_id"])
    return changed
