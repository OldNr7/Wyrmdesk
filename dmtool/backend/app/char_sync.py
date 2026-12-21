"""Character sync with the Charaktererstellung. Pure functions only, no network or DB here - a sync route
(the next Etappe) fetches the snapshots and hands them to merge(), then writes the result back on both
sides."""
import hashlib
from typing import Any, Optional

from .db import IMAGE_EXTS, UPLOAD_DIR

# The pictures of a snapshot: field (a checksum) -> column.
PICTURES = {"avatar_hash": "avatar_path", "image_hash": "image_path"}


def picture_file(path: str):
    return UPLOAD_DIR / path.rsplit("/", 1)[-1]


def image_hash(path: Optional[str]) -> Optional[str]:
    """A checksum instead of the path: the same picture has a different /uploads/… address on each side.
    An SVG is a class placeholder (char_import.py), which stands for "no picture". Something that can't be
    sent gets a mark of its own instead of None, which would mean the DM took the picture away."""
    if not path or path.lower().endswith(".svg"):
        return None
    file = picture_file(path)
    if file.suffix.lstrip(".").lower() not in IMAGE_EXTS or not file.is_file():
        return f"local:{path}"
    return hashlib.sha256(file.read_bytes()).hexdigest()


def character_snapshot(ch: dict) -> dict:
    """The synced part of a character (stat_block/play_state already parsed dicts): the columns from the
    plan, plus every top-level key of stat_block and play_state as its own field, pictures as a checksum.
    notes are DM-only and not part of it."""
    snapshot = {
        "name": ch["name"],
        "max_hp": ch["max_hp"],
        "ac": ch["ac"],
        "initiative_bonus": ch["initiative_bonus"],
        "current_hp": ch.get("current_hp"),
        "temp_hp": ch.get("temp_hp"),
        "avatar_hash": image_hash(ch.get("avatar_path")),
        "image_hash": image_hash(ch.get("image_path")),
    }
    for key, value in (ch.get("stat_block") or {}).items():
        snapshot[f"stat_block.{key}"] = value
    for key, value in (ch.get("play_state") or {}).items():
        snapshot[f"play_state.{key}"] = value
    return snapshot


# A library reference carries its own database's id (class_ref, subclass_ref, race_ref, background_ref,
# a feat, a spell_list/inventory/equipped entry); the two databases never share ids for the same content,
# so comparing them raw would report a change on every single sync. _REF_ID_KEYS names the keys that hold
# such an id, stripped before comparison (but kept, from whichever side wins, in the merge result -
# remapping a chosen remote value to local ids is char_import.py's job once it is actually applied).
_REF_ID_KEYS = {"id", "item_id"}
_MISSING = object()


def _normalized(value: Any) -> Any:
    if isinstance(value, dict):
        drop_id = bool(_REF_ID_KEYS & value.keys()) and "name" in value
        return {k: _normalized(v) for k, v in value.items() if not (drop_id and k in _REF_ID_KEYS)}
    if isinstance(value, list):
        return [_normalized(v) for v in value]
    return value


def equal(a: Any, b: Any) -> bool:
    """The same content, whichever database's library ids it carries."""
    return _normalized(a) == _normalized(b)


# Fields that say the same thing together (a people is its name and the library entry): merged and decided
# as one, or a sheet could end up named after one side and calculated from the other. The page shows them
# as one too (SYNC_GROUPS in static/app.js).
GROUPS = [tuple(f"stat_block.{k}" for k in keys) for keys in (
    ("class_ref", "char_class", "class_key"), ("subclass_ref", "subclass"), ("race_ref", "race"),
    ("background_ref", "background"), ("abilities", "ability_base", "ability_choice"), ("speed", "speed_ft"),
)] + [("initiative_bonus", "stat_block.initiative_adjust")]


def group_of(key: str) -> tuple:
    return next((g for g in GROUPS if key in g), (key,))


def _filled(value: Any) -> Any:
    """Nothing is nothing, whether the field is missing or empty."""
    return None if value is _MISSING or value in (None, "", [], {}) else value


def _torn(group: tuple, base: dict, local: dict, remote: dict) -> list[str]:
    """The differing fields of a group both sides changed; empty if only one of them did."""
    differing = [k for k in group if not equal(_filled(local.get(k)), _filled(remote.get(k)))]
    changed = lambda side: any(not equal(_filled(side.get(k)), _filled(base.get(k))) for k in differing)
    return differing if changed(local) and changed(remote) else []


def merge(base: dict, local: dict, remote: dict) -> tuple[dict, list[str]]:
    """A three-way merge of two character_snapshot() results against their common base, field by field
    (the flat keys character_snapshot produces, "stat_block."/"play_state." prefixes included).

    Only one side changed a field (from the base to something equal to local's or remote's value only):
    that side wins. Both changed it to the same value: no conflict either. Both changed it to different
    values: a conflict - the Kampagnenbuch (local) wins for now and the field name is reported, until
    there is a dialog for the DM to decide (Etappe 5; the Aufwand section in the plan names this as the
    deliberately simple stand-in for the first working sync). A field missing from a dict (added/removed
    on one side) acts the same as any other value, via the _MISSING sentinel - a field missing from the
    result is simply not written back.

    The fields of a group (GROUPS) go together: once both sides changed one, all that differ are in conflict."""
    result: dict = {}
    torn = {key for group in GROUPS for key in _torn(group, base, local, remote)}
    conflicts: list[str] = []
    for key in sorted(set(base) | set(local) | set(remote)):
        b, l, r = base.get(key, _MISSING), local.get(key, _MISSING), remote.get(key, _MISSING)
        if equal(l, r):
            value = l
        else:
            local_changed, remote_changed = not equal(l, b), not equal(r, b)
            if key in torn:
                conflicts.append(key)
                value = l
            elif remote_changed and not local_changed:
                value = r
            elif local_changed and not remote_changed:
                value = l
            else:
                conflicts.append(key)
                value = l
        if value is not _MISSING:
            result[key] = value
    return result, conflicts


def apply_snapshot(snapshot: dict) -> tuple[dict, dict, dict]:
    """The inverse of character_snapshot: columns, stat_block and play_state sorted back apart (same split
    as charcreator's app/sync.py). The picture checksums are left out (char_sync_flow.py fetches
    and sets the pictures). A value from the remote side may still carry the
    Charaktererstellung's own library ids - remapping those to local ones is char_import.py's job
    (remap_sheet), applied by the caller once the sheet/play state are split apart here."""
    fields: dict = {}
    stat_block: dict = {}
    play_state: dict = {}
    for key, value in snapshot.items():
        if key.startswith("stat_block."):
            stat_block[key[len("stat_block."):]] = value
        elif key.startswith("play_state."):
            play_state[key[len("play_state."):]] = value
        elif key not in PICTURES:
            fields[key] = value
    return fields, stat_block, play_state
