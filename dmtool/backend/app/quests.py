"""Quests during play: the Quests tab of the battlemap's Schnellzugriff and the DM's notes on a quest.

A quest (entries.type = 'quest') can be in focus (entries.focus, several at once): it then stands at the top
of the tab. Notes taken at the table go into entries.dm_log, a list of {"id", "d", "t", "text"} (date, time,
text), shown in the Kampagnenbuch as well. Both are columns of their own, not entry fields: the Kampagnenbuch
saves the fields as a whole and would otherwise overwrite a note added on the battlemap meanwhile.
For the DM only: nothing here is served on the beamer or player side (public.py).
"""
import json
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .db import get_conn, row_to_dict

router = APIRouter()

STATUSES = ("offen", "erledigt", "gescheitert", "aufgegeben")


class NoteIn(BaseModel):
    text: str


def _quest_row(conn, entry_id: int, campaign_id=None):
    row = conn.execute("SELECT * FROM entries WHERE id = ? AND type = 'quest'", (entry_id,)).fetchone()
    if row is None or (campaign_id is not None and row["campaign_id"] != campaign_id):
        raise HTTPException(404, "quest not found")
    return row


def _noted_row(conn, entry_id: int, campaign_id=None):
    """Notes from the table are kept on quests and riddles (riddles.py)."""
    row = conn.execute("SELECT * FROM entries WHERE id = ? AND type IN ('quest', 'riddle')", (entry_id,)).fetchone()
    if row is None or (campaign_id is not None and row["campaign_id"] != campaign_id):
        raise HTTPException(404, "entry not found")
    return row


def _log(row) -> list[dict]:
    return json.loads(row["dm_log"] or "[]")


def quest_index(campaign_id) -> list[dict]:
    """The campaign's quests, lean: [{id, name, status, focus, giver}], by name."""
    if campaign_id is None:
        return []
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT e.id, e.name, e.status, e.focus, p.name AS giver FROM entries e "
            "LEFT JOIN entries p ON p.id = e.parent_id WHERE e.campaign_id = ? AND e.type = 'quest' "
            "ORDER BY e.name COLLATE NOCASE", (campaign_id,),
        ).fetchall()
        return [{"id": r["id"], "name": r["name"], "status": r["status"] or "offen", "focus": bool(r["focus"]),
                 "giver": r["giver"]} for r in rows]


def quest_detail(campaign_id, entry_id: int) -> dict:
    """One quest in full for the DM: texts, secrets, quest giver, notes."""
    with get_conn() as conn:
        row = _quest_row(conn, entry_id, campaign_id)
        quest = row_to_dict(row)
        quest["fields"] = json.loads(quest["fields"] or "{}")
        quest["status"] = quest["status"] or "offen"
        quest["focus"] = bool(quest["focus"])
        quest["dm_log"] = _log(row)
        quest["giver"] = None
        if row["parent_id"]:
            giver = conn.execute("SELECT id, type, name FROM entries WHERE id = ?", (row["parent_id"],)).fetchone()
            if giver is not None:
                quest["giver"] = row_to_dict(giver)
        return quest


def set_focus(campaign_id, entry_id: int, focus: bool) -> None:
    with get_conn() as conn:
        _quest_row(conn, entry_id, campaign_id)
        conn.execute("UPDATE entries SET focus = ? WHERE id = ?", (int(focus), entry_id))


async def set_status(campaign_id, entry_id: int, status: str) -> None:
    """Like the Kampagnenbuch's own status select: the quest board on the beamer follows (stamp)."""
    if status not in STATUSES:
        raise HTTPException(422, "unknown status")
    with get_conn() as conn:
        row = _quest_row(conn, entry_id, campaign_id)
        conn.execute("UPDATE entries SET status = ?, updated_at = datetime('now') WHERE id = ?", (status, entry_id))
    from .main import _refresh_board  # late: main imports this module
    await _refresh_board(row["campaign_id"])


def add_note(campaign_id, entry_id: int, text: str) -> list[dict]:
    text = text.strip()
    if not text:
        raise HTTPException(422, "empty note")
    now = datetime.now()
    with get_conn() as conn:
        log = _log(_noted_row(conn, entry_id, campaign_id))
        log.append({"id": max((n["id"] for n in log), default=0) + 1,
                    "d": now.strftime("%Y-%m-%d"), "t": now.strftime("%H:%M"), "text": text})
        conn.execute("UPDATE entries SET dm_log = ? WHERE id = ?", (json.dumps(log, ensure_ascii=False), entry_id))
        return log


def edit_note(campaign_id, entry_id: int, note_id: int, text: str | None) -> list[dict]:
    """Change a note's text; None or an empty text deletes it."""
    with get_conn() as conn:
        log = _log(_noted_row(conn, entry_id, campaign_id))
        if not any(n["id"] == note_id for n in log):
            raise HTTPException(404, "note not found")
        text = (text or "").strip()
        log = [dict(n, text=text) if n["id"] == note_id else n for n in log if text or n["id"] != note_id]
        conn.execute("UPDATE entries SET dm_log = ? WHERE id = ?", (json.dumps(log, ensure_ascii=False), entry_id))
        return log


# ---------- Kampagnenbuch: the notes on the quest's page ----------

@router.post("/api/entries/{entry_id}/dm-log")
def kb_add_note(entry_id: int, body: NoteIn):
    return add_note(None, entry_id, body.text)


@router.patch("/api/entries/{entry_id}/dm-log/{note_id}")
def kb_edit_note(entry_id: int, note_id: int, body: NoteIn):
    return edit_note(None, entry_id, note_id, body.text)


@router.delete("/api/entries/{entry_id}/dm-log/{note_id}")
def kb_delete_note(entry_id: int, note_id: int):
    return edit_note(None, entry_id, note_id, None)


class FocusIn(BaseModel):
    focus: bool


@router.put("/api/entries/{entry_id}/focus")
def kb_set_focus(entry_id: int, body: FocusIn):
    set_focus(None, entry_id, body.focus)
    return {"ok": True}
