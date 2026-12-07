"""The quest board on the beamer: a notice board with the campaign's quests nailed to it as notes.

A quest is on the board when its "Am Anschlagbrett" box is ticked (entries.fields.board). Its note shows the
notice text (fields.notice, else the quest's summary), the reward and the signature (fields.signature, else the
quest giver's name); fields.style picks the kind of note. The board is shown like a handout
(settings.handout.board): a snapshot, rebuilt whenever a quest on it changes, so the beamer needs no database.
"""
import json

from .i18n import t as _t

STYLES = ("auftrag", "gesucht", "bekanntmachung", "notiz")
# More notes don't fit readably on one projected board; the newest stay.
MAX_NOTES = 12


def _stamp(status: str) -> str | None:
    return {"erledigt": _t("Erledigt"), "gescheitert": _t("Gescheitert"), "aufgegeben": _t("Aufgegeben")}.get(status)


def notes(conn, campaign_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT e.id, e.name, e.summary, e.status, e.image, e.fields, p.name AS giver FROM entries e "
        "LEFT JOIN entries p ON p.id = e.parent_id WHERE e.campaign_id = ? AND e.type = 'quest' ORDER BY e.id DESC",
        (campaign_id,),
    ).fetchall()
    out = []
    for r in rows:
        f = json.loads(r["fields"] or "{}")
        if not f.get("board"):
            continue
        style = f.get("style") if f.get("style") in STYLES else "auftrag"
        out.append({
            "id": r["id"], "title": r["name"], "style": style,
            "text": (f.get("notice") or "").strip() or r["summary"] or "",
            "reward": (f.get("reward") or "").strip(),
            "signature": (f.get("signature") or "").strip() or r["giver"] or "",
            "image": r["image"] if style == "gesucht" else None,
            "stamp": _stamp(r["status"]),
        })
        if len(out) >= MAX_NOTES:
            break
    out.reverse()  # oldest first: they are nailed up first, the new ones go on top
    return out


def handout(conn, campaign_id: int, focus: int | None = None) -> dict:
    board_notes = notes(conn, campaign_id)
    if focus is not None and not any(n["id"] == focus for n in board_notes):
        focus = None
    # Whatever hangs on the board is known to the players.
    ids = [n["id"] for n in board_notes]
    if ids:
        conn.execute(f"UPDATE entries SET known = 1 WHERE NOT known AND id IN ({','.join('?' * len(ids))})", ids)
    return {"entry_id": None, "title": _t("Anschlagbrett"), "image": None, "text": None, "sheet": None,
            "player_qr": False,
            "board": {"campaign_id": campaign_id, "heading": _t("Aushänge"), "notes": board_notes, "focus": focus}}
