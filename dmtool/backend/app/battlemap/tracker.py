"""Link to the combat tracker (app/combat, same process and database).

Follows the encounter the tracker currently shows on its player display, so the
map knows whose turn it is, who is down and who is still hidden. It reads the
tracker's tables directly and looks again whenever a fight changes (internal.changed()
wakes it; POLL_SECONDS is only the fallback). Turn and combatant changes made here
call the tracker's functions directly (act()).
"""
import asyncio
import inspect

from .. import internal
from ..db import get_conn

# The tracker's player display, loaded by the beamer browser itself (run.py sets it).
TRACKER_DISPLAY_URL = ""
POLL_SECONDS = 5

# configured: always, the tracker is part of this process (the battlemap page still asks).
state: dict = {"configured": True, "display_url": TRACKER_DISPLAY_URL, "ok": False, "encounter_id": None, "encounter": None,
               "round": None, "current_combatant_id": None, "combatants": []}


def combatant_status(combatant_id: int | None) -> dict:
    if combatant_id is None:
        return {}
    c = next((c for c in state["combatants"] if c["id"] == combatant_id), None)
    if c is None:
        return {}
    return {
        "current": c["id"] == state["current_combatant_id"],
        "dead": c["current_hp"] <= 0,
        "hidden": bool(c["is_hidden"]),
        "boss": bool(c["is_boss"]),
    }


def _avatar(path: str | None) -> str | None:
    if not path:
        return None
    return path.lstrip("/") if path.startswith("/kb/") else f"tracker{path}"


def _combat():
    from ..combat import display, main  # late: the tracker part is loaded next to this one
    return display, main


async def _fetch() -> dict:
    display, combat = _combat()
    with combat.get_conn() as conn:
        encounter_id = display.get_display_encounter_id(conn)
        enc = combat._encounter_detail(conn, encounter_id) if encounter_id is not None else None
    if enc is None:
        return {**state, "ok": True, "encounter_id": None, "encounter": None, "round": None,
                "current_combatant_id": None, "combatants": []}
    combatants = [
        {
            "id": c["id"], "name": c["name"], "kind": c["kind"],
            # The Kampagnenbuch's character behind a party member: the same in every encounter.
            "character_id": c.get("ref_id") if c.get("source") == "roster" else None,
            "current_hp": c["current_hp"],
            "max_hp": c["max_hp"], "temp_hp": c.get("temp_hp", 0), "ac": c.get("ac"),
            "initiative": c.get("initiative"), "initiative_bonus": c.get("initiative_bonus"),
            "status_effects": c.get("status_effects") or [],
            "is_hidden": c.get("is_hidden", 0), "is_boss": c.get("is_boss", 0),
            # Served through our own proxies (/kb for the Kampagnenbuch's portraits, /tracker for older ones
            # still kept by the tracker), so the player display needs no second origin.
            "avatar": _avatar(c.get("avatar_path")),
        }
        for c in enc["combatants"]
    ]
    return {**state, "ok": True, "encounter_id": encounter_id, "encounter": enc["name"], "round": enc["round"],
            "current_combatant_id": enc["current_combatant_id"], "combatants": combatants}


async def poll_forever(on_change) -> None:
    while True:
        try:
            new = await _fetch()
        except Exception:
            new = {**state, "ok": False}
        if new != state:
            state.clear()
            state.update(new)
            await on_change()
        # Any change in a fight wakes the loop (internal.changed(), and actions sent from here).
        try:
            await asyncio.wait_for(_wake.wait(), POLL_SECONDS)
        except asyncio.TimeoutError:
            pass
        _wake.clear()


_wake = asyncio.Event()


async def act(fn, *args):
    """A change through one of the tracker's functions (app/combat/main.py), as its DM view would make it:
    the tracker's DM view, this watcher, the battlemap and the beamer follow at once."""
    result = fn(*args)
    if inspect.isawaitable(result):
        result = await result
    internal.changed()
    _wake.set()
    return result


def encounter(encounter_id: int) -> dict:
    """An encounter as the tracker shows it (combatants in turn order, with their sheets)."""
    _, combat = _combat()
    with get_conn() as conn:
        return combat._encounter_detail(conn, encounter_id)


def encounters() -> list[dict]:
    """Every encounter, grouped by campaign, newest first as the tracker lists them."""
    _, combat = _combat()
    with get_conn() as conn:
        campaigns = conn.execute("SELECT id, name FROM campaigns ORDER BY id").fetchall()
    return [{"id": c["id"], "name": c["name"],
             "encounters": [{"id": e["id"], "name": e["name"]} for e in combat.list_encounters(c["id"])]}
            for c in campaigns]
