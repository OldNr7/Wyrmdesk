"""Campaign templates: a snapshot of one campaign with everything in it, to start it anew as often as
wanted (the same adventure with a second group).

A template is one row in campaign_templates; its data is the campaign's rows as they were, as JSON:
entries, sessions, timeline events, documents, player characters, the tracker's encounters with their
combatants and the battlemap's scenes with their tokens. Ids inside are the old ones; a new campaign
from it gets new ids and every reference between the rows is carried over (parent places, the
characters' entries, a session's encounters, a token's combatant). Texts link by name ([[Phandalin]]),
so they need nothing.

Pictures in /uploads and /tokens are never deleted, so a template just keeps their addresses. Map
images and fog masks are deleted with their scene, so the template keeps copies of its own (tpl-…
in the maps folder, removed with the template) and every new campaign gets copies again.

Starting from a template the DM picks whether the player characters come along (a new group usually
brings its own) and whether the play so far is reset: nothing known to the players, every session
planned again without recap and notes, timeline events of played sessions gone, fog closed again,
fights at their start with full hit points.
"""
import json
import shutil
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .battlemap import audio
from .battlemap.db import MAP_DIR
from .db import get_conn, set_setting
from .i18n import t as _t

router = APIRouter()

VERSION = 1


def _rows(conn, sql: str, *args) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, args)]


def _columns(conn, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def _insert(conn, table: str, row: dict, cols: dict) -> int:
    """A row into table, without its old id and with only the columns the table has (a template
    from before a migration lacks new ones, they take their defaults)."""
    if table not in cols:
        cols[table] = _columns(conn, table)
    values = {k: v for k, v in row.items() if k in cols[table] and k != "id"}
    names = ", ".join(values)
    return conn.execute(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' * len(values))})",
                        tuple(values.values())).lastrowid


def _copy_map(name: Optional[str], prefix: str) -> Optional[str]:
    """A copy of a map image or fog mask under a new name, None if the file is gone."""
    if not name or not (MAP_DIR / name).is_file():
        return None
    ext = name.rsplit(".", 1)[-1] if "." in name else "png"
    new = f"{prefix}-{uuid4().hex[:12]}.{ext}"
    shutil.copyfile(MAP_DIR / name, MAP_DIR / new)
    return new


def _map_files(data: dict) -> list[str]:
    return [s[k] for s in data.get("scenes", []) for k in ("map_file", "fog_base") if s.get(k)]


def snapshot(conn, campaign_id: int) -> dict:
    campaign = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if campaign is None:
        raise HTTPException(404, _t("Kampagne nicht gefunden"))
    data = {
        "version": VERSION,
        "campaign": {"name": campaign["name"], "calendar": campaign["calendar"], "today": campaign["today"]},
        "entries": _rows(conn, "SELECT * FROM entries WHERE campaign_id = ? ORDER BY id", campaign_id),
        "sessions": _rows(conn, "SELECT * FROM sessions WHERE campaign_id = ? ORDER BY number, id", campaign_id),
        "events": _rows(conn, "SELECT * FROM events WHERE campaign_id = ? ORDER BY id", campaign_id),
        "documents": _rows(conn, "SELECT * FROM documents WHERE campaign_id = ? ORDER BY sort_order, id", campaign_id),
        "characters": _rows(conn, "SELECT * FROM characters WHERE campaign_id = ? ORDER BY id", campaign_id),
        "encounters": [{**e, "combatants": _rows(conn, "SELECT * FROM combatants WHERE encounter_id = ? ORDER BY id", e["id"])}
                       for e in _rows(conn, "SELECT * FROM encounters WHERE campaign_id = ? ORDER BY id", campaign_id)],
        "scenes": [{**s, "tokens": _rows(conn, "SELECT * FROM tokens WHERE scene_id = ? ORDER BY id", s["id"])}
                   for s in _rows(conn, "SELECT * FROM scenes WHERE campaign_id = ? ORDER BY sort_order, id", campaign_id)],
    }
    # Sounds don't go along, the moods name theirs (audio.mood_names).
    for row in (*data["entries"], *data["encounters"]):
        row["audio"] = audio.mood_names(conn, row.get("audio"))
    for s in data["scenes"]:
        s["map_file"] = _copy_map(s["map_file"], "tpl")
        s["fog_base"] = _copy_map(s["fog_base"], "tpl")
        s["audio"] = audio.mood_names(conn, s.get("audio"))
        s["areas"] = audio.areas_names(conn, s.get("areas"))
    return data


def _counts(data: dict) -> dict:
    return {"entries": len([e for e in data["entries"] if e["type"] != "pc"]), "sessions": len(data["sessions"]),
            "characters": len(data["characters"]), "encounters": len(data["encounters"]), "scenes": len(data["scenes"])}


def instantiate(conn, data: dict, name: str, with_characters: bool, reset: bool) -> int:
    """A new campaign from a template's data; returns its id."""
    cols: dict = {}
    c = data["campaign"]
    cid = conn.execute("INSERT INTO campaigns (name, calendar, today) VALUES (?, ?, ?)",
                       (name, c.get("calendar"), c.get("today"))).lastrowid

    # Entries first (without "liegt in", that points at entries not made yet). Without the player
    # characters their 'pc' entries stay behind as well: they belong to the other group.
    entry_ids: dict[int, int] = {}
    for e in data["entries"]:
        if e["type"] == "pc" and not with_characters:
            continue
        # Reset: the quests' focus, the DM's notes from the table (quests.py) and the hints given in a
        # riddle (riddles.py) are play, too.
        played = {"known": 0, "focus": 0, "dm_log": "[]", "play": "{}"} if reset else {}
        if reset and e["type"] == "riddle":
            played["status"] = "offen"  # a riddle solved in the old campaign is to be solved anew
        entry_ids[e["id"]] = _insert(conn, "entries", {**e, "campaign_id": cid, "parent_id": None, **played,
                                                       "audio": audio.mood_ids(conn, e.get("audio"))}, cols)
    for e in data["entries"]:
        if e["id"] in entry_ids and e.get("parent_id") in entry_ids:
            conn.execute("UPDATE entries SET parent_id = ? WHERE id = ?", (entry_ids[e["parent_id"]], entry_ids[e["id"]]))

    char_ids: dict[int, int] = {}
    if with_characters:
        for ch in data["characters"]:
            # A fresh sync_uid: this is a new character, even when the template's was linked to one in
            # the Charaktererstellung (two campaigns from one template must not share an identity there).
            row = {**ch, "campaign_id": cid, "entry_id": entry_ids.get(ch.get("entry_id")), "sync_uid": str(uuid4()),
                   "sync_rev": 0, "sync_base": None, "synced_at": None, "sync_conflict": None, "sync_restore": None,
                   "sync_pictures": 0, "sync_off": 0, "sync_missing": 0}
            if reset:
                row.update(current_hp=None, temp_hp=0, play_state=None, state_updated_at=None)
            char_ids[ch["id"]] = _insert(conn, "characters", row, cols)
    # An entry may name its character (fields.tracker_character_id).
    for e in data["entries"]:
        fields = json.loads(e.get("fields") or "{}")
        if e["id"] in entry_ids and "tracker_character_id" in fields:
            new = char_ids.get(fields["tracker_character_id"])
            if new is None:
                del fields["tracker_character_id"]
            else:
                fields["tracker_character_id"] = new
            conn.execute("UPDATE entries SET fields = ? WHERE id = ?", (json.dumps(fields), entry_ids[e["id"]]))

    # Fights: a player character in one is that character, so without them only the monsters remain.
    encounter_ids: dict[int, int] = {}
    combatant_ids: dict[int, int] = {}
    left_out: set[int] = set()  # the other group's characters in the fights; their tokens go too
    for enc in data["encounters"]:
        fighters = enc.get("combatants", [])
        row = {**enc, "campaign_id": cid, "current_combatant_id": None, "audio": audio.mood_ids(conn, enc.get("audio"))}
        if reset:
            row.update(round=1, current_turn_index=0, status="active")
        new_enc = _insert(conn, "encounters", row, cols)
        encounter_ids[enc["id"]] = new_enc
        for f in fighters:
            f = {**f, "encounter_id": new_enc}
            if f["source"] == "roster":
                if f.get("ref_id") not in char_ids:
                    left_out.add(f["id"])
                    continue
                f["ref_id"] = char_ids[f["ref_id"]]
            if reset:
                f.update(current_hp=f["max_hp"], temp_hp=0, initiative=None, status_effects="[]")
            combatant_ids[f["id"]] = _insert(conn, "combatants", f, cols)
        if not reset and enc.get("current_combatant_id") in combatant_ids:
            conn.execute("UPDATE encounters SET current_combatant_id = ? WHERE id = ?",
                         (combatant_ids[enc["current_combatant_id"]], new_enc))

    session_ids: dict[int, int] = {}
    for s in data["sessions"]:
        old_encs = json.loads(s.get("encounter_ids") or "[]")
        row = {**s, "campaign_id": cid, "tracker_session_id": None,
               "encounter_ids": json.dumps([encounter_ids[i] for i in old_encs if i in encounter_ids])}
        if reset:
            row.update(status="planned", played_on=None, game_start=None, game_end=None, recap="", log="[]")
        session_ids[s["id"]] = _insert(conn, "sessions", row, cols)

    # The timeline: what happened in a played session is the other group's story.
    for ev in data["events"]:
        if reset and ev.get("session_id") is not None:
            continue
        _insert(conn, "events", {**ev, "campaign_id": cid, "session_id": session_ids.get(ev.get("session_id"))}, cols)

    # Diverse Dokumente; their files in /uploads are never deleted, the address is enough.
    for doc in data.get("documents", []):
        _insert(conn, "documents", {**doc, "campaign_id": cid}, cols)

    for s in data["scenes"]:
        tokens = s.get("tokens", [])
        row = {**s, "campaign_id": cid, "map_file": _copy_map(s.get("map_file"), "scene"),
               "fog_base": None if reset else _copy_map(s.get("fog_base"), "fog")}
        row.pop("tokens", None)
        row["audio"] = audio.mood_ids(conn, s.get("audio"))
        row["areas"] = audio.areas_ids(conn, s.get("areas"))
        if reset:
            row.update(fog_ops="[]", vision_polys="[]")
        sid = _insert(conn, "scenes", row, cols)
        for t in tokens:
            if t.get("combatant_id") in left_out or (t.get("character_id") is not None and t["character_id"] not in char_ids):
                continue
            _insert(conn, "tokens", {**t, "scene_id": sid, "combatant_id": combatant_ids.get(t.get("combatant_id")),
                                     "character_id": char_ids.get(t.get("character_id")),
                                     "encounter_id": encounter_ids.get(t.get("encounter_id"))}, cols)
    return cid


# ---------- into a campaign that exists (a quest from a file, a part of another campaign) ----------
#
# Only the entries come along (no player characters, sessions, timeline, documents, fights or maps: those
# belong to the other campaign's play). Entries are matched by name, as [[links]] are: a name the campaign
# has already stays as it is, or, when asked, takes the template's texts and fields (same type only). What
# happened at the table (status, known to the players, focus, the DM's notes, a riddle's play) always stays.
# New entries start as new ones in a template would (reset). "Liegt in" and the like point at the new entry
# or at the campaign's own one of that name.

UPDATED = ("summary", "body", "secrets")
NOT_MERGED = ("sessions", "events", "documents", "characters", "encounters", "scenes")
# What marks a campaign's intro chapter ("Kapitel 0: Einleitung", db.add_intro_chapter): no content of its own.
INTRO_FIELDS = ("intro", "ddb_ref", "ddb_chapter", "ddb_order")


def _key(name: str) -> str:
    return (name or "").strip().lower()


def _content(e: dict) -> dict:
    """What an entry of the template would give an existing one: its texts, fields and picture, as far as
    they are not empty (an empty text in the template never wipes the campaign's)."""
    values = {k: e[k] for k in UPDATED if (e.get(k) or "").strip()}
    fields = json.loads(e.get("fields") or "{}")
    fields.pop("tracker_character_id", None)  # the campaign's own link to a character stays
    if fields.get("intro"):
        for k in INTRO_FIELDS:
            fields.pop(k, None)
    fields = {k: v for k, v in fields.items() if v not in ("", None, [], {})}
    if fields:
        values["fields"] = fields
    if e.get("image"):
        values["image"] = e["image"]
    return values


def _campaign_entries(conn, campaign_id: int) -> tuple[dict, Optional[dict]]:
    """The campaign's entries by name, and its intro chapter."""
    if conn.execute("SELECT 1 FROM campaigns WHERE id = ?", (campaign_id,)).fetchone() is None:
        raise HTTPException(404, _t("Kampagne nicht gefunden"))
    rows = [dict(r) for r in conn.execute("SELECT * FROM entries WHERE campaign_id = ?", (campaign_id,))]
    intro = next((r for r in rows if r["type"] == "location" and json.loads(r["fields"] or "{}").get("intro")), None)
    return {_key(r["name"]): r for r in rows}, intro


def _classify(e: dict, have: dict, intro: Optional[dict]) -> tuple[str, Optional[dict]]:
    """new, existing (same type, matched), conflict (the name is another type's) or skip, with the match.
    The intro chapter goes to the campaign's own, whatever it is called (its name follows the UI language)."""
    if e["type"] == "pc":
        return "skip", None
    if e["type"] == "location" and json.loads(e.get("fields") or "{}").get("intro"):
        if intro is not None:
            return "existing", intro
        return ("new", None) if _content(e) else ("skip", None)  # one the DM deleted stays deleted
    old = have.get(_key(e["name"]))
    if old is None:
        return "new", None
    return ("existing", old) if old["type"] == e["type"] else ("conflict", old)


def merge_plan(conn, data: dict, campaign_id: int) -> dict:
    """What merge_into would do: new entries, those the campaign has already and the template has
    something for (may be updated), names that are another type's (left alone) and what the template
    holds that is not taken over."""
    have, intro = _campaign_entries(conn, campaign_id)
    plan = {"new": [], "existing": [], "conflicts": []}
    for e in data["entries"]:
        kind, old = _classify(e, have, intro)
        item = {"type": e["type"], "name": e["name"]}
        if kind == "new":
            plan["new"].append(item)
        elif kind == "existing" and _content(e):
            plan["existing"].append({**item, "name": old["name"]})
        elif kind == "conflict":
            plan["conflicts"].append({**item, "existing_type": old["type"]})
    plan["not_merged"] = {k: len(data.get(k, [])) for k in NOT_MERGED if data.get(k)}
    return plan


def merge_into(conn, data: dict, campaign_id: int, update_existing: bool) -> dict:
    """The template's entries into an existing campaign (see above); returns the plan with counts."""
    plan = merge_plan(conn, data, campaign_id)
    have, intro = _campaign_entries(conn, campaign_id)
    cols: dict = {}
    ids: dict[int, int] = {}       # template id → entry id in the campaign (new or matched)
    created: set[int] = set()
    updated: set[int] = set()
    for e in data["entries"]:
        kind, old = _classify(e, have, intro)
        if kind == "new":
            fields = json.loads(e.get("fields") or "{}")
            fields.pop("tracker_character_id", None)  # no characters come along
            row = {**e, "campaign_id": campaign_id, "parent_id": None, "fields": json.dumps(fields),
                   "known": 0, "focus": 0, "dm_log": "[]", "play": "{}", "audio": audio.mood_ids(conn, e.get("audio"))}
            row.pop("created_at", None)
            row.pop("updated_at", None)
            if e["type"] == "riddle":
                row["status"] = "offen"
            new_id = _insert(conn, "entries", row, cols)
            have[_key(e["name"])] = {"id": new_id, "type": e["type"], "name": e["name"]}
            ids[e["id"]] = new_id
            created.add(e["id"])
        elif kind == "existing":
            ids[e["id"]] = old["id"]
            values = _content(e) if update_existing else {}
            if values:
                if "fields" in values:
                    values["fields"] = json.dumps({**json.loads(old.get("fields") or "{}"), **values["fields"]})
                sets = ", ".join(f"{k} = ?" for k in values)
                conn.execute(f"UPDATE entries SET {sets}, updated_at = datetime('now') WHERE id = ?",
                             (*values.values(), old["id"]))
                updated.add(e["id"])
        # conflict: another type under this name; nothing changes, and nothing is put in or under it.
    for e in data["entries"]:
        if e["id"] not in created and e["id"] not in updated:
            continue
        parent = ids.get(e.get("parent_id"))
        if parent is not None and parent != ids[e["id"]]:
            conn.execute("UPDATE entries SET parent_id = ? WHERE id = ?", (parent, ids[e["id"]]))
    plan["created"] = len(created)
    plan["updated"] = len(updated)
    return plan


# ---------- API ----------

class TemplateIn(BaseModel):
    name: str
    note: str = ""


class FromTemplateIn(BaseModel):
    name: str
    with_characters: bool = False
    reset: bool = True


def _template(r) -> dict:
    data = json.loads(r["data"])
    return {"id": r["id"], "name": r["name"], "note": r["note"], "source_name": r["source_name"],
            "created_at": r["created_at"], "counts": _counts(data)}


@router.get("/api/templates")
def list_templates():
    with get_conn() as conn:
        return [_template(r) for r in conn.execute("SELECT * FROM campaign_templates ORDER BY created_at DESC, id DESC")]


@router.post("/api/campaigns/{campaign_id}/templates")
def create_template(campaign_id: int, body: TemplateIn):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Die Vorlage braucht einen Namen.")
    with get_conn() as conn:
        data = snapshot(conn, campaign_id)
        try:
            tid = conn.execute(
                "INSERT INTO campaign_templates (name, note, source_campaign_id, source_name, data) VALUES (?, ?, ?, ?, ?)",
                (name, body.note.strip(), campaign_id, data["campaign"]["name"], json.dumps(data))).lastrowid
        except Exception:
            for f in _map_files(data):
                (MAP_DIR / f).unlink(missing_ok=True)
            raise
        return _template(conn.execute("SELECT * FROM campaign_templates WHERE id = ?", (tid,)).fetchone())


@router.delete("/api/templates/{template_id}")
def delete_template(template_id: int):
    with get_conn() as conn:
        r = conn.execute("SELECT data FROM campaign_templates WHERE id = ?", (template_id,)).fetchone()
        if r is None:
            raise HTTPException(404, _t("Vorlage nicht gefunden"))
        conn.execute("DELETE FROM campaign_templates WHERE id = ?", (template_id,))
    for f in _map_files(json.loads(r["data"])):
        (MAP_DIR / f).unlink(missing_ok=True)
    return {"ok": True}


@router.post("/api/templates/{template_id}/campaigns")
def campaign_from_template(template_id: int, body: FromTemplateIn):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, _t("Bitte einen Namen angeben."))
    with get_conn() as conn:
        r = conn.execute("SELECT data FROM campaign_templates WHERE id = ?", (template_id,)).fetchone()
        if r is None:
            raise HTTPException(404, _t("Vorlage nicht gefunden"))
        data = json.loads(r["data"])
        if data.get("version", 0) > VERSION:
            raise HTTPException(400, "Die Vorlage stammt aus einer neueren Version des Kampagnenbuchs.")
        cid = instantiate(conn, data, name, body.with_characters, body.reset)
        set_setting(conn, "campaign_id", cid)
        row = conn.execute("SELECT * FROM campaigns WHERE id = ?", (cid,)).fetchone()
    return {"id": row["id"], "name": row["name"]}


class MergeIn(BaseModel):
    campaign_id: int
    update_existing: bool = False


def _template_data(conn, template_id: int) -> dict:
    r = conn.execute("SELECT data FROM campaign_templates WHERE id = ?", (template_id,)).fetchone()
    if r is None:
        raise HTTPException(404, _t("Vorlage nicht gefunden"))
    data = json.loads(r["data"])
    if data.get("version", 0) > VERSION:
        raise HTTPException(400, "Die Vorlage stammt aus einer neueren Version des Kampagnenbuchs.")
    return data


@router.get("/api/templates/{template_id}/merge")
def template_merge_plan(template_id: int, campaign_id: int):
    """What taking the template into the campaign would do (nothing is written)."""
    with get_conn() as conn:
        return merge_plan(conn, _template_data(conn, template_id), campaign_id)


@router.post("/api/templates/{template_id}/merge")
def template_merge(template_id: int, body: MergeIn):
    with get_conn() as conn:
        return merge_into(conn, _template_data(conn, template_id), body.campaign_id, body.update_existing)
