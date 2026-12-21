"""Riddles: prepared in the Kampagnenbuch (entries.type = 'riddle'), run from the battlemap, shown on the beamer.

A riddle's entry holds what the players get to read (body: the task, image), what only the DM sees (secrets:
consequences and notes) and, as fields, the solution (fields.solution), the hints in the order they are given
(fields.hints, a list of texts) and the look of the tablet on the beamer (fields.material). It may belong to a
quest or a place (parent_id). Status "offen" or "gelöst".

What happened at the table is play, kept apart from the fields (the Kampagnenbuch saves the fields as a whole):
entries.play counts the hints given so far ("hints": n) and holds the answer box, entries.dm_log the DM's notes
(quests.py).

The answer box (Lösungsfeld): the solution as empty lines on the beamer, a combination lock when it is digits only.
Chosen per riddle in the Kampagnenbuch (fields.answer "feld"; "zettel", the default, shows the solution in words once
solved); the box stands below the riddle from the start. The DM uncovers single letters as help ("revealed": positions in the solution) and
types in what the players answer ("guesses": [{"t", "text", "ok"}], "last": {"text", "ok", "n"}). A right answer
solves the riddle. The beamer gets the boxes with only the uncovered letters, and the last answer the players gave
(they said it aloud anyway), never the solution before it is solved.

On the beamer a riddle is shown like a handout (settings.handout.riddle), a snapshot rebuilt whenever the
riddle changes. It carries only what the players may see: the task, the hints given so far, the solution once
the riddle is solved. Never the hints still to come, the solution before, or the DM's texts.
"""
import json
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import live
from .db import get_conn, get_settings, row_to_dict, set_setting
from .i18n import t as _t

router = APIRouter()

STATUSES = ("offen", "gelöst")
MATERIALS = ("pergament", "stein", "magisch", "holz", "nebel")


def _row(conn, entry_id: int, campaign_id=None):
    row = conn.execute("SELECT * FROM entries WHERE id = ? AND type = 'riddle'", (entry_id,)).fetchone()
    if row is None or (campaign_id is not None and row["campaign_id"] != campaign_id):
        raise HTTPException(404, "riddle not found")
    return row


def _fields(row) -> dict:
    return json.loads(row["fields"] or "{}")


def _hints(fields: dict) -> list[str]:
    return [h.strip() for h in fields.get("hints") or [] if isinstance(h, str) and h.strip()]


def _given(row, hints: list[str]) -> int:
    """How many hints the players have, never more than there are (hints may have been deleted since)."""
    n = json.loads(row["play"] or "{}").get("hints", 0)
    return max(0, min(int(n or 0), len(hints)))


def _play(row) -> dict:
    return json.loads(row["play"] or "{}")


def _fold(text: str) -> str:
    """For comparing answers: case, spaces and punctuation don't count, ä = ae, ß = ss."""
    text = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return "".join(c for c in text if c.isalnum())


def cells(solution: str) -> list[dict]:
    """The solution as boxes: {"c": letter} for each letter or digit, {"gap": true} between words, {"fixed": ","}
    for punctuation, which stands as it is."""
    out = []
    for ch in solution.strip():
        if ch.isspace():
            if out and not out[-1].get("gap"):
                out.append({"gap": True})
        elif ch.isalnum():
            out.append({"c": ch.upper()})
        else:
            out.append({"fixed": ch})
    return out


def box_kind(solution: str) -> str:
    chars = [c for c in solution if c.isalnum()]
    return "digits" if chars and all(c.isdigit() for c in chars) else "letters"


def _box(row, solution: str, solved: bool) -> dict | None:
    """The answer box as the beamer shows it, or None while it is off."""
    play = _play(row)
    if _fields(row).get("answer") != "feld" or not solution:
        return None
    revealed = set(play.get("revealed") or [])
    shown = []
    for i, cell in enumerate(cells(solution)):
        if "c" in cell:
            shown.append({"c": cell["c"] if solved or i in revealed else None})
        else:
            shown.append(cell)
    box = {"kind": box_kind(solution), "cells": shown, "guess": None}
    last = play.get("last")
    if last:
        # The letters of the answer in the order of the boxes, for the beamer to write into them.
        letters = [c.upper() for c in last["text"] if c.isalnum()]
        box["guess"] = {"chars": letters, "ok": last["ok"], "n": last["n"]}
    return box


def handout(conn, row) -> dict:
    """The riddle as the beamer shows it: only what the players may see."""
    f = _fields(row)
    hints = _hints(f)
    solved = (row["status"] or "offen") == "gelöst"
    material = f.get("material") if f.get("material") in MATERIALS else MATERIALS[0]
    solution = (f.get("solution") or "").strip()
    return {"entry_id": row["id"], "title": row["name"], "image": None, "text": None, "sheet": None,
            "player_qr": False,
            "riddle": {"id": row["id"], "title": row["name"], "task": row["body"] or "", "image": row["image"],
                       "material": material, "hints": hints[:_given(row, hints)], "solved": solved,
                       "solution": solution if solved else "", "box": _box(row, solution, solved),
                       "solved_label": _t("Gelöst")}}


def shown_id(conn) -> int | None:
    shown = get_settings(conn)["handout"]
    riddle = (shown or {}).get("riddle")
    return riddle["id"] if riddle else None


async def refresh(entry_id: int) -> None:
    """The riddle changed: if it is on the beamer, the beamer shows the change right away."""
    with get_conn() as conn:
        if shown_id(conn) != entry_id:
            return
        row = conn.execute("SELECT * FROM entries WHERE id = ? AND type = 'riddle'", (entry_id,)).fetchone()
        set_setting(conn, "handout", handout(conn, row) if row is not None else None)
    await live.notify()


async def show(campaign_id, entry_id: int, on: bool = True) -> None:
    """Puts the riddle on the beamer (in place of a handout or the quest board) or takes it off again."""
    with get_conn() as conn:
        row = _row(conn, entry_id, campaign_id)
        if on:
            set_setting(conn, "handout", handout(conn, row))
            # What was on the beamer is known to the players.
            conn.execute("UPDATE entries SET known = 1 WHERE id = ? AND NOT known", (entry_id,))
        elif shown_id(conn) == entry_id:
            set_setting(conn, "handout", None)
        else:
            return
    await live.notify()


def index(campaign_id) -> list[dict]:
    """The campaign's riddles, lean: [{id, name, status, parent}], by name."""
    if campaign_id is None:
        return []
    with get_conn() as conn:
        shown = shown_id(conn)
        rows = conn.execute(
            "SELECT e.id, e.name, e.status, p.name AS parent FROM entries e "
            "LEFT JOIN entries p ON p.id = e.parent_id WHERE e.campaign_id = ? AND e.type = 'riddle' "
            "ORDER BY e.name COLLATE NOCASE", (campaign_id,),
        ).fetchall()
        return [{"id": r["id"], "name": r["name"], "status": r["status"] or "offen", "parent": r["parent"],
                 "shown": r["id"] == shown} for r in rows]


def detail(campaign_id, entry_id: int) -> dict:
    """One riddle in full for the DM: task, solution, all hints and how many are given, notes."""
    with get_conn() as conn:
        row = _row(conn, entry_id, campaign_id)
        riddle = row_to_dict(row)
        f = _fields(row)
        hints = _hints(f)
        riddle.update(fields=f, hints=hints, given=_given(row, hints), solution=(f.get("solution") or "").strip(),
                      status=row["status"] or "offen", dm_log=json.loads(row["dm_log"] or "[]"),
                      shown=shown_id(conn) == entry_id, parent=None)
        play = _play(row)
        riddle.pop("play", None)
        riddle.update(answer="feld" if f.get("answer") == "feld" else "zettel", box_kind=box_kind(riddle["solution"]), cells=cells(riddle["solution"]),
                      revealed=sorted(play.get("revealed") or []), guesses=play.get("guesses") or [])
        if row["parent_id"]:
            parent = conn.execute("SELECT id, type, name FROM entries WHERE id = ?", (row["parent_id"],)).fetchone()
            if parent is not None:
                riddle["parent"] = row_to_dict(parent)
        return riddle


async def update(campaign_id, entry_id: int, hints: int | None = None, status: str | None = None,
                 reveal: int | None = None, guess: str | None = None, reset: bool = False) -> dict | None:
    """What the DM does with a riddle at the table; the beamer follows.
    hints: how many hints the players have now. status: solve it, or open it again.
    reveal: uncover (or cover again) the letter at that place of the solution. guess: an answer of the players;
    returns {"ok": ...} for it, and a right answer solves the riddle. reset: start it anew, as if never played (no
    hints given, no letters uncovered, no answers, open again; after a test, say)."""
    if status is not None and status not in STATUSES:
        raise HTTPException(422, "unknown status")
    result = None
    with get_conn() as conn:
        row = _row(conn, entry_id, campaign_id)
        play = {} if reset else _play(row)
        if reset:
            status = "offen"
        solution = (_fields(row).get("solution") or "").strip()
        if hints is not None:
            play["hints"] = max(0, min(hints, len(_hints(_fields(row)))))
        if reveal is not None:
            places = [i for i, cell in enumerate(cells(solution)) if "c" in cell]
            if reveal not in places:
                raise HTTPException(422, "no letter there")
            revealed = set(play.get("revealed") or [])
            revealed ^= {reveal}
            play["revealed"] = sorted(i for i in revealed if i in places)
        if guess is not None:
            text = guess.strip()
            if not _fold(text):
                raise HTTPException(422, "empty answer")
            ok = bool(solution) and _fold(text) == _fold(solution)
            play.setdefault("guesses", []).append({"t": datetime.now().strftime("%H:%M"), "text": text, "ok": ok})
            play["last"] = {"text": text, "ok": ok, "n": (play.get("last") or {}).get("n", 0) + 1}
            result = {"ok": ok}
            if ok:
                status = "gelöst"
        if status == "offen":
            play.pop("last", None)  # opened again: the boxes start empty (but for the letters uncovered)
        conn.execute("UPDATE entries SET play = ? WHERE id = ?", (json.dumps(play, ensure_ascii=False), entry_id))
        if status is not None:
            conn.execute("UPDATE entries SET status = ?, updated_at = datetime('now') WHERE id = ?", (status, entry_id))
    await refresh(entry_id)
    return result


# ---------- Kampagnenbuch ----------

class PlayIn(BaseModel):
    hints: int | None = None
    status: str | None = None


class ShowIn(BaseModel):
    on: bool = True


@router.post("/api/riddles/{entry_id}/display")
async def kb_show(entry_id: int, body: ShowIn):
    await show(None, entry_id, body.on)
    return {"ok": True}


@router.patch("/api/riddles/{entry_id}/play")
async def kb_play(entry_id: int, body: PlayIn):
    await update(None, entry_id, body.hints, body.status)
    return detail(None, entry_id)
