"""The sync Ablauf itself: fetches a campaign's Charaktererstellung state (sync_client.SyncClient),
decides fast-forward/push/three-way merge per character (char_sync.py), applies the result and writes
back the agreed sync_rev/sync_base, and imports newly finished characters (char_import.py, same path a
manual import takes). Network calls happen with no DB connection held open; each character's write is its
own transaction (get_conn()), so one failing character doesn't lose what already succeeded for the others.

A connection problem (SyncClient raises SyncError) never blocks or crashes anything: the campaign's
sync_last_error is set and whatever did not go out stays "changed since the last sync" (characters.sync_rev/
synced_at are simply not advanced), so the next sync picks it up again - no separate dirty flag needed.

Two triggers call into this module: a save of a synced character (characters.py, via
internal.on_character_changed) schedules a debounced sync a bit later; run.py wires up the rest (session
start/end, app start) by calling schedule_sync directly. A single process-wide lock keeps two syncs - of
any campaigns - from ever running at once, since they all touch the same sqlite database.
"""
import asyncio
import hashlib
import json
import threading
from datetime import date
from typing import Optional

from starlette.concurrency import run_in_threadpool

from . import internal, tracker
from .char_import import CLASS_PORTRAITS, Library, portrait_class, remap_sheet
from .char_sync import PICTURES, apply_snapshot, character_snapshot, equal, group_of, image_hash, merge, picture_file
from .characters import CharacterFields, character_row, new_version
from .db import UPLOAD_DIR, get_conn, row_to_dict
from .library import content_fingerprint, create_character_row, save_image
from .i18n import lang, t as _t
from .links import rename_links
from .sync_client import SyncClient, SyncError

DEBOUNCE_SECONDS = 30

_sync_lock = threading.Lock()
_pending: dict[int, asyncio.TimerHandle] = {}


# ---------- scheduling: a sync a bit after something changed, never two at once ----------

def schedule_sync(campaign_id: int, delay: float = DEBOUNCE_SECONDS) -> None:
    """Coalesces repeated changes within `delay` seconds into one sync. Callable from any thread: a plain
    def route runs in a worker, the timer belongs to the event loop. A no-op outside a running server
    (most tests, a one-off script): nothing would ever run it."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        if (loop := internal.loop()) is not None:
            loop.call_soon_threadsafe(schedule_sync, campaign_id, delay)
        return
    existing = _pending.get(campaign_id)
    if existing is not None:
        existing.cancel()
    _pending[campaign_id] = loop.call_later(delay, lambda: loop.create_task(_run_scheduled(campaign_id)))


async def _run_scheduled(campaign_id: int) -> None:
    _pending.pop(campaign_id, None)
    await run_in_threadpool(sync_campaign, campaign_id)


def _on_character_changed(campaign_id: int) -> None:
    schedule_sync(campaign_id)


def sync_all_configured() -> None:
    """Every campaign with a Charaktererstellung set up, right away (app start)."""
    with get_conn() as conn:
        ids = [r["id"] for r in conn.execute(
            "SELECT id FROM campaigns WHERE sync_url IS NOT NULL AND sync_campaign_token IS NOT NULL "
            "AND sync_key IS NOT NULL"
        )]
    for campaign_id in ids:
        schedule_sync(campaign_id, delay=0)


# ---------- the Ablauf ----------

def sync_campaign(campaign_id: int) -> dict:
    """One sync of one campaign. Always returns a report, never raises."""
    with _sync_lock:
        return _sync_campaign(campaign_id)


def _local_changed(local: dict) -> bool:
    synced_at = local.get("synced_at") or ""
    return (local.get("updated_at") or "") > synced_at or (local.get("state_updated_at") or "") > synced_at


def _stamp(row: dict) -> str:
    """The version of a row a snapshot was taken from, for synced_at: an edit saved after that (while the
    network call ran) is newer and still counts as changed."""
    return max(row.get("updated_at") or "", row.get("state_updated_at") or "")


def _refresh_pending(conn, campaign_id: int) -> None:
    """campaigns.sync_last_conflicts/sync_last_restores/sync_last_deletions name every character currently awaiting the DM
    (status line) - kept current both after a sync run and right after the DM dealt with one, not just on
    the next run."""
    for column, source in (("sync_last_conflicts", "sync_conflict"), ("sync_last_restores", "sync_restore")):
        names = [r["name"] for r in conn.execute(
            f"SELECT name FROM characters WHERE campaign_id = ? AND {source} IS NOT NULL", (campaign_id,)
        )]
        conn.execute(f"UPDATE campaigns SET {column} = ? WHERE id = ?", (json.dumps(names), campaign_id))
    deletions = [{"side": "there", "id": r["id"], "name": r["name"]} for r in conn.execute(
        "SELECT id, name FROM characters WHERE campaign_id = ? AND sync_missing = 1 AND sync_off = 0", (campaign_id,))]
    deletions += [{"side": "here", "sync_uid": r["sync_uid"], "name": r["name"]} for r in conn.execute(
        "SELECT sync_uid, name FROM sync_deleted WHERE campaign_id = ? AND present = 1 AND decided = 0", (campaign_id,))]
    conn.execute("UPDATE campaigns SET sync_last_deletions = ? WHERE id = ?", (json.dumps(deletions), campaign_id))
    row = conn.execute("SELECT sync_last_missing FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if row["sync_last_missing"]:
        missing = json.loads(row["sync_last_missing"])
        still = {r["id"] for r in conn.execute(
            "SELECT id FROM characters WHERE campaign_id = ? AND sync_rev = 0 AND sync_off = 0", (campaign_id,))}
        missing["here"] = [m for m in missing["here"] if m["id"] in still]
        conn.execute("UPDATE campaigns SET sync_last_missing = ? WHERE id = ?", (json.dumps(missing), campaign_id))


def _note_missing(campaign_id: int, heads_by_uid: dict) -> None:
    """Which characters exist only here, and which ones there are still nobody's (drafts, so not imported):
    for the DM to create or match (match_missing). Nothing is created there without being asked for."""
    with get_conn() as conn:
        known = {r[0] for r in conn.execute("SELECT sync_uid FROM characters UNION SELECT sync_uid FROM sync_deleted")}
        here = [{"id": r["id"], "name": r["name"]} for r in conn.execute(
            "SELECT id, name, sync_uid FROM characters WHERE campaign_id = ? AND sync_rev = 0 AND sync_off = 0 ORDER BY name",
            (campaign_id,)) if r["sync_uid"] not in heads_by_uid]
        there = [{"sync_uid": uid, "name": h.get("name") or "?"} for uid, h in heads_by_uid.items() if uid not in known]
        conn.execute("UPDATE campaigns SET sync_last_missing = ? WHERE id = ?",
                     (json.dumps({"here": here, "there": there}), campaign_id))


def _record_result(campaign_id: int, error: Optional[str]) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE campaigns SET sync_last_at = ?, sync_last_error = ? WHERE id = ?",
                    (new_version(), error, campaign_id))
        _refresh_pending(conn, campaign_id)


def _sync_campaign(campaign_id: int) -> dict:
    with get_conn() as conn:
        campaign = row_to_dict(conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone())
    if campaign is None:
        return {"error": "campaign not found"}
    if not (campaign.get("sync_url") and campaign.get("sync_campaign_token") and campaign.get("sync_key")):
        return {"skipped": "not configured"}

    client = SyncClient(campaign["sync_url"], campaign["sync_campaign_token"], campaign["sync_key"])
    try:
        heads = client.heads()
    except SyncError as e:
        _record_result(campaign_id, str(e))
        return {"error": str(e)}

    heads_by_uid = {h["sync_uid"]: h for h in heads}
    finished = {h["sync_uid"] for h in heads if h["status"] == "fertig"}
    with get_conn() as conn:
        local_rows = [row_to_dict(r) for r in conn.execute(
            "SELECT * FROM characters WHERE campaign_id = ? AND sync_uid IS NOT NULL AND sync_off = 0", (campaign_id,)
        )]
        # Not to import: here already (also without sync, or in another campaign), or deleted here.
        known = {r[0] for r in conn.execute("SELECT sync_uid FROM characters UNION SELECT sync_uid FROM sync_deleted")}
        # Deleted on one side is never deleted on the other: the DM is asked (see _refresh_pending).
        conn.executemany("UPDATE characters SET sync_missing = ? WHERE id = ?",
                         [(int(r["sync_rev"] > 0 and r["sync_uid"] not in heads_by_uid), r["id"]) for r in local_rows])
        conn.executemany("UPDATE sync_deleted SET present = ? WHERE sync_uid = ?",
                         [(int(r[0] in finished), r[0]) for r in conn.execute(
                             "SELECT sync_uid FROM sync_deleted WHERE campaign_id = ?", (campaign_id,)).fetchall()])
    local_by_uid = {r["sync_uid"]: r for r in local_rows}
    _check_content(client, campaign_id)

    # Characters known on both sides where either side moved since the last agreed rev, plus characters
    # finished there that this campaign has never seen: one batched fetch covers both needs. A character
    # already awaiting the DM's decision (sync_conflict set) is left alone - re-merging it here would
    # recompute the same conflict and could shift the values under an open dialog.
    to_fetch = {uid for uid, h in heads_by_uid.items() if uid in local_by_uid and
               not local_by_uid[uid].get("sync_conflict") and
               (h["rev"] != (local_by_uid[uid]["sync_rev"] or 0) or _local_changed(local_by_uid[uid])
                or not local_by_uid[uid]["sync_pictures"])}
    new_finished = [h["sync_uid"] for h in heads if h["sync_uid"] in finished - known]
    remote_by_uid: dict[str, dict] = {}
    if to_fetch or new_finished:
        try:
            for row in client.characters(sorted(to_fetch | set(new_finished))):
                remote_by_uid[row["sync_uid"]] = row
        except SyncError as e:
            _record_result(campaign_id, str(e))
            return {"error": str(e)}

    new_conflicts: list[str] = []
    updated: list[str] = []  # changed here: an open character list reloads
    errors: list[str] = []
    for uid in to_fetch:
        local = local_by_uid[uid]
        head = heads_by_uid[uid]
        if uid not in remote_by_uid:
            continue  # deleted there since heads()
        # Synced last before pictures travelled: what each side has was never compared, so merge.
        first_pictures = not local["sync_pictures"]
        local_changed = _local_changed(local) or first_pictures
        remote_changed = head["rev"] != (local["sync_rev"] or 0) or first_pictures
        try:
            if remote_changed and not local_changed:
                conflicted = False
                if not _apply_remote(client, local, remote_by_uid[uid]):  # edited here since: both changed
                    conflicted = _merge_and_push(client, local, remote_by_uid[uid])
            elif local_changed and not remote_changed:
                conflicted = _push(client, local)
            else:
                conflicted = _merge_and_push(client, local, remote_by_uid[uid])
            if conflicted:
                new_conflicts.append(local["name"])
            if remote_changed:
                updated.append(local["name"])
        except SyncError as e:
            errors.append(f"{local['name']}: {e}")

    imported = 0
    for uid in new_finished:
        if uid not in remote_by_uid:
            continue
        name = remote_by_uid[uid]["snapshot"].get("name") or "?"
        try:
            same = _imported_before(campaign_id, uid, name, heads_by_uid)
            if same is None:
                _import_new(client, campaign_id, remote_by_uid[uid])
                imported += 1
                continue
            if _merge_and_push(client, same, remote_by_uid[uid]):
                new_conflicts.append(name)
            updated.append(name)
        except SyncError as e:
            errors.append(f"{name}: {e}")

    _note_missing(campaign_id, heads_by_uid)
    errors += _deliver_snapshots(client, campaign_id, heads_by_uid)
    if updated or imported:
        tracker.sync_character({})  # fights and the beamer show the new values
    _record_result(campaign_id, "; ".join(errors) or None)
    return {"new_conflicts": new_conflicts, "updated": updated, "errors": errors, "imported": imported}


def _check_content(client: SyncClient, campaign_id: int) -> None:
    """Notes whether the content pack there is still the state of the library here. The Wyrmdesk contents
    were chosen instead of the own library, so they are never outdated; a Charaktererstellung that can't
    tell yet (older version) changes nothing."""
    try:
        there = client.content()
    except SyncError:
        return
    with get_conn() as conn:
        own_library = not str(there.get("source") or "").startswith("wyrmdesk:") and conn.execute(
            "SELECT EXISTS (SELECT 1 FROM char_options UNION ALL SELECT 1 FROM custom_items "
            "UNION ALL SELECT 1 FROM custom_spells)").fetchone()[0]
        outdated = bool(own_library) and there.get("fingerprint") != content_fingerprint(conn)
        conn.execute("UPDATE campaigns SET sync_content_outdated = ? WHERE id = ?", (int(outdated), campaign_id))


def _write_fields(conn, local: dict, fields: dict, stat_block: dict, play_state: dict) -> None:
    """Writes a synced snapshot straight onto the local row - no updated_at version check, the sync's own
    base_rev already guarded against overwriting a newer local edit (see merge())."""
    name = fields.get("name", local["name"])
    conn.execute(
        "UPDATE characters SET name = ?, max_hp = ?, ac = ?, initiative_bonus = ?, current_hp = ?, temp_hp = ?, "
        "stat_block = ?, play_state = ?, updated_at = ?, state_updated_at = ? WHERE id = ?",
        (name, fields.get("max_hp", local["max_hp"]), fields.get("ac", local["ac"]),
         fields.get("initiative_bonus", local["initiative_bonus"]), fields.get("current_hp"),
         fields.get("temp_hp") or 0, json.dumps(stat_block), json.dumps(play_state), new_version(),
         new_version(), local["id"]),
    )
    conn.execute("UPDATE characters SET current_hp = MIN(max_hp, COALESCE(current_hp, max_hp)) WHERE id = ?",
                (local["id"],))
    if local.get("entry_id") and name != local["name"]:
        entry = conn.execute("SELECT name FROM entries WHERE id = ?", (local["entry_id"],)).fetchone()
        if entry is not None and entry["name"] != name:
            rename_links(conn, local["campaign_id"], entry["name"], name)
            conn.execute("UPDATE entries SET name = ? WHERE id = ?", (name, local["entry_id"]))


def _mark_synced(conn, char_id: int, rev: int, snapshot: dict, stamp: str) -> None:
    """Both sides agree on this state. stamp: _stamp() of the row the snapshot belongs to."""
    conn.execute("UPDATE characters SET sync_rev = ?, sync_base = ?, synced_at = ?, sync_pictures = 1 WHERE id = ?",
                (rev, json.dumps(snapshot), stamp, char_id))


def _set_base(conn, char_id: int, rev: int, snapshot: dict) -> None:
    """The remote version is merged in here, but the result still has to go out: the next merge starts
    from it (what was merged or decided is not in dispute again), synced_at stays behind."""
    conn.execute("UPDATE characters SET sync_rev = ?, sync_base = ?, sync_pictures = 1 WHERE id = ?",
                (rev, json.dumps(snapshot), char_id))


def _locked_row(conn, char_id: int) -> Optional[dict]:
    """The row as it is right now, with the database locked for writing until the commit: whatever is
    decided from it cannot overwrite an edit saved in between."""
    conn.execute("BEGIN IMMEDIATE")
    return row_to_dict(conn.execute("SELECT * FROM characters WHERE id = ?", (char_id,)).fetchone())


def _read(conn, char_id: int):
    return conn.execute("SELECT * FROM characters WHERE id = ?", (char_id,)).fetchone()


def _base(row: dict) -> dict:
    """The last state both sides agreed on. Without one, or from before pictures travelled, neither side is
    taken to have had a picture: one that exists on one side only then goes to the other."""
    base = json.loads(row["sync_base"]) if row["sync_base"] else {}
    return base if row["sync_pictures"] else {**base, **dict.fromkeys(PICTURES)}


def _stored_picture(checksum: str) -> Optional[str]:
    """The path of a picture that was fetched before."""
    if not checksum.isalnum():
        return None
    file = next(iter(UPLOAD_DIR.glob(f"sync-{checksum}.*")), None)
    return f"/uploads/{file.name}" if file else None


_PICTURE_TYPES = ((b"\xff\xd8\xff", "jpg"), (b"GIF8", "gif"), (b"RIFF", "webp"))


def _fetch_pictures(client: SyncClient, local: dict, snapshot: dict) -> dict[str, str]:
    """Downloads the pictures of a remote snapshot that differ from the ones here, before the database is
    locked. checksum -> path; the file is named by its checksum, so none is fetched twice."""
    pictures = {}
    for key, col in PICTURES.items():
        checksum = snapshot.get(key)
        if not checksum or checksum == image_hash(local.get(col)):
            continue
        path = _stored_picture(checksum)
        if path is None:
            data = client.picture(checksum)
            if hashlib.sha256(data).hexdigest() != checksum:
                raise SyncError(None, "picture does not match its checksum")
            ext = next((e for magic, e in _PICTURE_TYPES if data.startswith(magic)), "png")
            path = f"/uploads/sync-{checksum}.{ext}"
            picture_file(path).write_bytes(data)
        pictures[checksum] = path
    return pictures


def _set_picture(conn, row: dict, col: str, path: Optional[str], stat_block: dict) -> None:
    """The portrait belongs to the notes entry as well; without one the class placeholder takes its place,
    as with an import."""
    if col == "avatar_path":
        cls = None if path else portrait_class(stat_block)
        if cls:
            path = save_image((CLASS_PORTRAITS / f"{cls}.svg").read_bytes(), f"{cls}.svg", allow_svg=True)
        if row.get("entry_id"):
            conn.execute("UPDATE entries SET image = ? WHERE id = ?", (path, row["entry_id"]))
    conn.execute(f"UPDATE characters SET {col} = ? WHERE id = ?", (path, row["id"]))


def _write_snapshot(conn, row: dict, snapshot: dict, pictures: Optional[dict[str, str]] = None) -> dict:
    """Writes a whole snapshot onto the row; returns the row as it is afterwards. pictures: the files of
    checksums that are not the row's own (_fetch_pictures)."""
    fields, stat_block, play_state = apply_snapshot(snapshot)
    remap_sheet(Library(conn), stat_block, play_state)
    _write_fields(conn, row, fields, stat_block, play_state)
    for key, col in PICTURES.items():
        checksum = snapshot.get(key)
        if key in snapshot and checksum != image_hash(row[col]) and (not checksum or checksum in (pictures or {})):
            _set_picture(conn, row, col, pictures[checksum] if checksum else None, stat_block)
    return row_to_dict(_read(conn, row["id"]))


def _apply_remote(client: SyncClient, local: dict, remote_rev_row: dict) -> bool:
    """Only the Charaktererstellung changed: take its version over as is (fast-forward). False (and
    nothing done) if the character was edited here since the sync looked."""
    char_id = local["id"]
    pictures = _fetch_pictures(client, local, remote_rev_row["snapshot"])
    with get_conn() as conn:
        row = _locked_row(conn, char_id)
        if _local_changed(row):
            return False
        _note_restore(conn, row, remote_rev_row["snapshot"], remote_rev_row)
        written = _write_snapshot(conn, row, remote_rev_row["snapshot"], pictures)
        _mark_synced(conn, char_id, remote_rev_row["rev"], remote_rev_row["snapshot"], _stamp(written))
    return True


def _push(client: SyncClient, local: dict, attempt: int = 0) -> bool:
    """Sends the character as it is here on top of the last agreed rev. A 409 means it was saved again
    there meanwhile - fetch the newer version and fall back to a three-way merge against it. Returns
    whether a new conflict is now pending (always False unless that fallback hits one)."""
    with get_conn() as conn:
        row = row_to_dict(_read(conn, local["id"]))
        snapshot = character_snapshot(character_row(_read(conn, local["id"])))
    base = _base(row)
    _send_pictures(client, row, base, snapshot)
    if row["sync_base"] and equal(base, snapshot):
        # Nothing the other side doesn't have already: no pointless extra revision there.
        with get_conn() as conn:
            _mark_synced(conn, row["id"], row["sync_rev"], snapshot, _stamp(row))
        return False
    try:
        pushed = client.push(row["sync_uid"], row["sync_rev"] or 0, snapshot)
    except SyncError as e:
        if e.status != 409 or attempt >= 2:
            raise
        [fresher] = client.characters([row["sync_uid"]])
        return _merge_and_push(client, local, fresher, attempt=attempt + 1)
    with get_conn() as conn:
        _mark_synced(conn, row["id"], pushed["rev"], snapshot, _stamp(row))
    return False


def _send_pictures(client: SyncClient, row: dict, base: dict, snapshot: dict) -> None:
    """Uploads the pictures that changed here, ahead of the push naming them. One the other side can't take
    (too large, not a file of ours) stays here only: the snapshot then keeps what is there."""
    for key, col in PICTURES.items():
        checksum = snapshot[key]
        if not checksum or checksum == base.get(key):
            continue
        try:
            if checksum.startswith("local:"):
                raise SyncError(400, "not a picture that can be sent")
            file = picture_file(row[col])
            client.upload_picture(file.read_bytes(), file.suffix.lstrip("."))
        except SyncError as e:
            if e.status not in (400, 413):
                raise
            snapshot[key] = base.get(key)


def _merge_and_push(client: SyncClient, local: dict, remote_rev_row: dict, attempt: int = 0) -> bool:
    """Both sides changed: merge with three stands. Without a conflict the result is applied and pushed
    right away; a real conflict leaves its field as it is here and parks the decision in
    characters.sync_conflict for the DM (see resolve_conflict) - nothing goes out until they decide.
    Returns whether a new conflict is now pending."""
    remote = remote_rev_row["snapshot"]
    pictures = _fetch_pictures(client, local, remote)
    with get_conn() as conn:
        row = _locked_row(conn, local["id"])
        here = character_snapshot(character_row(_read(conn, row["id"])))
        base = _base(row)
        # merge() keeps a conflicting field at its current value here, so writing `result` as is never
        # changes a disputed field - no separate "hold its value" step needed.
        result, conflicts = merge(base, here, remote)
        _note_restore(conn, row, result, remote_rev_row)
        written = _write_snapshot(conn, row, result, pictures)
        if conflicts:
            _record_conflict(conn, row, remote_rev_row, base, here, conflicts, pictures)
            return True
        if result == remote:
            # The Charaktererstellung already has exactly this (e.g. the very first sync of a character
            # that already matched on both sides): nothing to push.
            _mark_synced(conn, row["id"], remote_rev_row["rev"], result, _stamp(written))
            return False
        _set_base(conn, row["id"], remote_rev_row["rev"], remote)
    return _push(client, local, attempt)


def _record_conflict(conn, row: dict, remote_rev_row: dict, base: dict, here: dict,
                     conflicts: list[str], pictures: dict[str, str]) -> None:
    """Everything resolve_conflict() and the dialog need later: the fields in dispute (all three stands)
    and the remote version they came from. The rest of the sheet is already merged into the character.
    pictures: checksum -> path of the ones in dispute, as far as they are here."""
    remote = remote_rev_row["snapshot"]
    shown = dict(pictures)
    for key, col in PICTURES.items():
        if key in conflicts:
            if here[key]:
                shown[here[key]] = row[col]
            if base.get(key) and base[key] not in shown and (path := _stored_picture(base[key])):
                shown[base[key]] = path
    pending = {
        "pictures": shown,
        "remote_rev": remote_rev_row["rev"],
        "remote": remote,
        "fields": {f: {"base": base.get(f), "local": here.get(f), "remote": remote.get(f)} for f in conflicts},
    }
    conn.execute("UPDATE characters SET sync_conflict = ? WHERE id = ?", (json.dumps(pending), row["id"]))


def _set_field(snapshot: dict, field: str, source: dict, key: Optional[str] = None) -> None:
    """snapshot[field] = source[key], where a field missing there goes missing here too."""
    key = key or field
    if key in source:
        snapshot[field] = source[key]
    else:
        snapshot.pop(field, None)


def resolve_conflict(char_id: int, choices: dict[str, str]) -> dict:
    """The DM's decision for a pending conflict: choices maps each disputed field to "local" or "remote".
    Only the fields given to "remote" are written, onto the character as it is now - it was played and
    edited on while the question was open. The sync that follows sends it out; not reachable, it stays
    "changed here" and goes with the next one, and the decision stands either way."""
    with _sync_lock:
        with get_conn() as conn:
            row = _locked_row(conn, char_id)
            if row is None:
                raise ValueError("character not found")
            if not row.get("sync_conflict"):
                raise ValueError("no conflict pending for this character")
            pending = json.loads(row["sync_conflict"])
            missing = set(pending["fields"]) - set(choices)
            if missing:
                raise ValueError(f"missing a choice for: {', '.join(sorted(missing))}")
            remote = pending.get("remote")
            if remote is None:  # recorded before the whole remote version was kept along
                remote = {**pending["resolved"], **{f: v["remote"] for f, v in pending["fields"].items()}}
            result = character_snapshot(character_row(_read(conn, char_id)))
            for field in pending["fields"]:
                if choices[field] == "remote":
                    _set_field(result, field, remote)
            _write_snapshot(conn, row, result, pending.get("pictures"))
            _set_base(conn, char_id, pending["remote_rev"], remote)
            conn.execute("UPDATE characters SET sync_conflict = NULL WHERE id = ?", (char_id,))
            _refresh_pending(conn, row["campaign_id"])
        _sync_campaign(row["campaign_id"])
    return {"ok": True}


# ---------- a player went back behind a state of the Kampagnenbuch ----------

def _note_restore(conn, row: dict, after: dict, remote_rev_row: dict) -> None:
    """Players may restore a version older than the DM's last changes (they are warned first). Taken over
    like any other change, but noted in characters.sync_restore for the DM: when, back to which version,
    and every field that is about to change here, before and after. Call it before writing `after`."""
    restores = [r for r in remote_rev_row.get("restores") or [] if r["rev"] > (row["sync_rev"] or 0)]
    if not restores:
        return
    here = character_snapshot(character_row(_read(conn, row["id"])))
    earlier = json.loads(row["sync_restore"])["fields"] if row.get("sync_restore") else {}
    fields = dict(earlier)
    for key in sorted(set(here) | set(after)):
        if key in PICTURES or equal({key: here[key]} if key in here else {},
                                                         {key: after[key]} if key in after else {}):
            continue
        # Not looked at yet and restored again: the state before the first one is what counts.
        change = {"before": here[key]} if key in here else {}
        if key in earlier:
            change = {k: v for k, v in earlier[key].items() if k == "before"}
        if key in after:
            change["after"] = after[key]
        fields[key] = change
    if fields:
        notice = {"at": restores[-1]["created_at"], "restored_at": restores[-1]["restored_at"], "fields": fields}
        conn.execute("UPDATE characters SET sync_restore = ? WHERE id = ?", (json.dumps(notice), row["id"]))


def answer_restore(char_id: int, take_back: list[str]) -> dict:
    """The DM has seen the notice: the fields in take_back get their value from before the restore again
    (an ordinary change here, so it goes out with the sync that follows), none of them accepts it as it
    is. A field changed since the notice keeps its newer value and is named in "skipped"."""
    with _sync_lock:
        with get_conn() as conn:
            row = _locked_row(conn, char_id)
            if row is None:
                raise ValueError("character not found")
            if not row.get("sync_restore"):
                raise ValueError("no notice pending for this character")
            fields = json.loads(row["sync_restore"])["fields"]
            unknown = set(take_back) - set(fields)
            if unknown:
                raise ValueError(f"not part of the notice: {', '.join(sorted(unknown))}")
            result = character_snapshot(character_row(_read(conn, char_id)))
            changed = {field for field in take_back if not equal(
                {"after": result[field]} if field in result else {},
                {k: v for k, v in fields[field].items() if k == "after"})}
            # What belongs together stays together: one of them changed, none is taken back.
            skipped = [field for field in take_back if changed.intersection(group_of(field))]
            for field in take_back:
                if field not in skipped:
                    _set_field(result, field, fields[field], "before")
            if len(skipped) < len(take_back):
                _write_snapshot(conn, row, result)
            conn.execute("UPDATE characters SET sync_restore = NULL WHERE id = ?", (char_id,))
            _refresh_pending(conn, row["campaign_id"])
        if take_back:
            _sync_campaign(row["campaign_id"])
    return {"ok": True, "skipped": skipped}


# ---------- snapshots, Verlauf ----------

class NotSynced(ValueError):
    pass


def _queue_snapshot(conn, char_id: int, label: str) -> None:
    """Keeps the character as it is now for the Charaktererstellung; the next sync hands it over."""
    row = _read(conn, char_id)
    conn.execute("DELETE FROM sync_snapshots WHERE character_id = ? AND label = ?", (char_id, label))
    conn.execute("INSERT INTO sync_snapshots (campaign_id, character_id, label, snapshot) VALUES (?, ?, ?, ?)",
                 (row["campaign_id"], char_id, label, json.dumps(character_snapshot(character_row(row)))))


def snapshot_session(conn, session: dict) -> None:
    """A session was played: the state of every synced character at its end gets a name."""
    day = date.fromisoformat(session["played_on"][:10]) if session.get("played_on") else date.today()
    label = _t("Nach Session {number} vom {date}", number=session["number"],
               date=day.strftime("%d.%m.%Y") if lang() == "de" else day.isoformat())
    for row in conn.execute(
            "SELECT ch.id FROM characters ch JOIN campaigns c ON c.id = ch.campaign_id WHERE c.id = ? "
            "AND c.sync_key IS NOT NULL AND ch.sync_rev > 0 AND ch.sync_off = 0", (session["campaign_id"],)).fetchall():
        _queue_snapshot(conn, row["id"], label)


def _deliver_snapshots(client: SyncClient, campaign_id: int, heads_by_uid: dict) -> list[str]:
    """Hands over the waiting snapshots, after the characters themselves (so their state is there already).
    Returns the errors; what failed waits for the next sync."""
    with get_conn() as conn:
        waiting = [row_to_dict(r) for r in conn.execute(
            "SELECT s.*, ch.sync_uid, ch.name FROM sync_snapshots s JOIN characters ch ON ch.id = s.character_id "
            "WHERE s.campaign_id = ? AND ch.sync_off = 0 ORDER BY s.id", (campaign_id,))]
    errors = []
    for w in waiting:
        if w["sync_uid"] not in heads_by_uid:
            continue  # deleted there: the DM is asked about it
        try:
            done = client.snapshot(w["sync_uid"], w["label"], json.loads(w["snapshot"]))
        except SyncError as e:
            errors.append(f"{w['name']}: {e}")
            continue
        with get_conn() as conn:
            conn.execute("DELETE FROM sync_snapshots WHERE id = ?", (w["id"],))
            # Versions added there for it carry no change of the character itself.
            conn.execute("UPDATE characters SET sync_rev = ? WHERE id = ? AND sync_rev = ?",
                         (done["rev"], w["character_id"], done["base_rev"]))
    return errors


def take_snapshot(char_id: int, label: str) -> dict:
    """"Stand festhalten" by the DM. delivered: false if the Charaktererstellung gets it later."""
    label = label.strip()[:80]
    if not label:
        raise ValueError(_t("Der Schnappschuss braucht einen Namen."))
    with _sync_lock:
        _, char = _synced(char_id)
        with get_conn() as conn:
            _queue_snapshot(conn, char_id, label)
        _sync_campaign(char["campaign_id"])
        with get_conn() as conn:
            left = conn.execute("SELECT 1 FROM sync_snapshots WHERE character_id = ? AND label = ?",
                                (char_id, label)).fetchone()
    return {"delivered": left is None}


def _synced(char_id: int) -> tuple[SyncClient, dict]:
    with get_conn() as conn:
        char = row_to_dict(_read(conn, char_id))
        campaign = char and conn.execute("SELECT * FROM campaigns WHERE id = ?", (char["campaign_id"],)).fetchone()
    if not char or not char["sync_rev"] or char["sync_off"] or not (
            campaign["sync_url"] and campaign["sync_campaign_token"] and campaign["sync_key"]):
        raise NotSynced(_t("Dieser Charakter wird nicht abgeglichen."))
    return SyncClient(campaign["sync_url"], campaign["sync_campaign_token"], campaign["sync_key"]), char


def history(char_id: int) -> list[dict]:
    """The versions of a character, kept in the Charaktererstellung only: needs the connection."""
    client, char = _synced(char_id)
    return client.history(char["sync_uid"])


def version(char_id: int, rev: int) -> Optional[dict]:
    """One version as a sheet to look at, and what going back to it would change, by area."""
    client, char = _synced(char_id)
    old = client.revision(char["sync_uid"], rev)
    if old is None:
        return None
    areas = client.compare(char["sync_uid"], rev)
    fields, stat_block, play_state = apply_snapshot(old["snapshot"])
    with get_conn() as conn:
        remap_sheet(Library(conn), stat_block, play_state)
        now = character_row(_read(conn, char_id))
    return {"created_at": old["created_at"], "author": old["author"], "areas": areas,
            "character": {**now, **fields, "stat_block": stat_block, "play_state": play_state}}


def roll_back(char_id: int, rev: int, fields: Optional[list[str]] = None) -> bool:
    """The DM goes back to a version, or to some of its fields: an ordinary change here that goes out with
    the sync that follows. Pictures stay. False if there is no such version."""
    with _sync_lock:
        client, char = _synced(char_id)
        old = client.revision(char["sync_uid"], rev)
        if old is None:
            return False
        with get_conn() as conn:
            row = _locked_row(conn, char_id)
            if row["sync_conflict"]:
                raise ValueError(_t("Zuerst den offenen Konflikt dieses Charakters entscheiden."))
            result = character_snapshot(character_row(_read(conn, char_id)))
            for field in set(result) | set(old["snapshot"]) if fields is None else fields:
                if field not in PICTURES:
                    _set_field(result, field, old["snapshot"])
            _write_snapshot(conn, row, result)
        tracker.sync_character({})
        _sync_campaign(char["campaign_id"])
    return True


# ---------- characters on one side only ----------

def set_off(char_id: int, off: bool) -> dict:
    """Takes a character out of the sync ("keep it here, on its own") or back in; what changed on both
    sides meanwhile is merged then."""
    with _sync_lock:
        with get_conn() as conn:
            row = _read(conn, char_id)
            if row is None:
                raise ValueError("character not found")
            conn.execute("UPDATE characters SET sync_off = ? WHERE id = ?", (int(off), char_id))
            _refresh_pending(conn, row["campaign_id"])
        if not off:
            _sync_campaign(row["campaign_id"])
    return {"ok": True}


def answer_deleted(campaign_id: int, sync_uid: str, again: bool) -> dict:
    """A character deleted here that still exists there: import it again, or leave it at that."""
    with _sync_lock:
        with get_conn() as conn:
            where = (sync_uid, campaign_id)
            if again:
                conn.execute("DELETE FROM sync_deleted WHERE sync_uid = ? AND campaign_id = ?", where)
            else:
                conn.execute("UPDATE sync_deleted SET decided = 1 WHERE sync_uid = ? AND campaign_id = ?", where)
            _refresh_pending(conn, campaign_id)
        if again:
            _sync_campaign(campaign_id)
    return {"ok": True}


def match_missing(campaign_id: int, choices: dict[int, str]) -> dict:
    """The DM's answer about characters that exist only here: "new" creates one there with the sheet, play
    state and pictures from here (never the DM's notes); a sync_uid says it is that one, and the sync that
    follows merges the two. Returns the characters that could not be created."""
    with _sync_lock:
        with get_conn() as conn:
            campaign = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
        if campaign is None or not (campaign["sync_url"] and campaign["sync_campaign_token"] and campaign["sync_key"]):
            raise NotSynced(_t("Für diese Kampagne ist kein Abgleich eingerichtet."))
        client = SyncClient(campaign["sync_url"], campaign["sync_campaign_token"], campaign["sync_key"])
        there = {h["sync_uid"] for h in client.heads()}
        matched = [uid for uid in choices.values() if uid != "new"]
        with get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            taken = {r[0] for r in conn.execute("SELECT sync_uid FROM characters")}
            if len(set(matched)) < len(matched) or any(uid not in there or uid in taken for uid in matched):
                raise ValueError(_t("Jeder Charakter dort kann nur zu einem hier gehören."))
            for char_id, uid in choices.items():
                if uid != "new":
                    conn.execute("UPDATE characters SET sync_uid = ? WHERE id = ? AND campaign_id = ? AND sync_rev = 0",
                                 (uid, char_id, campaign_id))
        errors = []
        for char_id in (c for c, uid in choices.items() if uid == "new"):
            with get_conn() as conn:
                row = row_to_dict(_read(conn, char_id))
                if row is None or row["campaign_id"] != campaign_id or row["sync_uid"] in there:
                    continue  # deleted meanwhile, or there already: the sync below sees to it
                snapshot = character_snapshot(character_row(_read(conn, char_id)))
                entry = conn.execute("SELECT fields FROM entries WHERE id = ?", (row["entry_id"],)).fetchone()
            player = (json.loads(entry["fields"] or "{}") if entry else {}).get("player")
            try:
                _send_pictures(client, row, {}, snapshot)
                made = client.create(row["sync_uid"], player or None, snapshot)
            except SyncError as e:
                errors.append(f"{row['name']}: {e}")
                continue
            with get_conn() as conn:
                _mark_synced(conn, char_id, made["rev"], snapshot, _stamp(row))
        _sync_campaign(campaign_id)
    return {"errors": errors}


def _imported_before(campaign_id: int, sync_uid: str, name: str, heads_by_uid: dict) -> Optional[dict]:
    """The character of the same name that came in by file before there was a sync (so with an identity of
    its own): it takes over this one instead of getting a double. None if there is none, or no single one."""
    with get_conn() as conn:
        rows = [row_to_dict(r) for r in conn.execute(
            "SELECT * FROM characters WHERE campaign_id = ? AND name = ? AND sync_rev = 0 AND sync_off = 0",
            (campaign_id, name))]
        rows = [r for r in rows if r["sync_uid"] not in heads_by_uid]
        if len(rows) != 1:
            return None
        conn.execute("UPDATE characters SET sync_uid = ? WHERE id = ?", (sync_uid, rows[0]["id"]))
        return {**rows[0], "sync_uid": sync_uid}


def _import_new(client: SyncClient, campaign_id: int, rev_row: dict) -> None:
    """A new character there (status "fertig", unknown sync_uid): imported the same way a manual import
    from the Charaktererstellung does, then marked synced right away."""
    snapshot = rev_row["snapshot"]
    pictures = _fetch_pictures(client, {}, snapshot)
    fields, stat_block, play_state = apply_snapshot(snapshot)
    with get_conn() as conn:
        remap_sheet(Library(conn), stat_block, play_state)
        char = create_character_row(conn, campaign_id, CharacterFields(
            name=fields.get("name") or "?", max_hp=fields.get("max_hp") or 1, ac=fields.get("ac") or 10,
            initiative_bonus=fields.get("initiative_bonus") or 0, stat_block=stat_block, sync_uid=rev_row["sync_uid"],
        ))
        if play_state:
            conn.execute("UPDATE characters SET play_state = ? WHERE id = ?", (json.dumps(play_state), char["id"]))
        for key, col in PICTURES.items():
            _set_picture(conn, char, col, pictures.get(snapshot.get(key)), stat_block)
        _mark_synced(conn, char["id"], rev_row["rev"], snapshot, new_version())
