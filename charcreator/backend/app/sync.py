"""Character sync with the Kampagnenbuch: this side is the central ledger (character_revisions), the
Kampagnenbuch merges (char_sync.py there). The interface under /api/sync/{campaign_token}/… is for the
Kampagnenbuch, not the admin or player frontend: access is through the campaign's sync key (header
X-Sync-Key, set/revoked in admin.py), not the admin password or the players' campaign password. The
actual three-way merge happens over there; this side only hands out state and takes in a new one (push),
with the same version check as a player's save (base_rev no longer current → 409, like a rejected
`git push`)."""
import hashlib
import json
import re
import shutil
import time
from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from .db import IMAGE_EXTS, UPLOAD_DIR, get_conn, row_to_dict
from .security import verify_password
from .i18n import t


# The pictures of a snapshot: field (a checksum) -> column.
PICTURES = {"avatar_hash": "avatar_path", "image_hash": "image_path"}


def _image_hash(path: Optional[str]) -> Optional[str]:
    """A checksum instead of the path: the same picture has a different /uploads/… address on each side."""
    if not path:
        return None
    file = UPLOAD_DIR / path.rsplit("/", 1)[-1]
    if not file.is_file():
        return None
    return hashlib.sha256(file.read_bytes()).hexdigest()


def character_snapshot(ch: dict) -> dict:
    """The synced part of a character (stat_block/play_state already parsed dicts): the columns from the
    plan, plus every top-level key of stat_block and play_state as its own field, pictures as a checksum."""
    snapshot = {
        "name": ch["name"],
        "max_hp": ch["max_hp"],
        "ac": ch["ac"],
        "initiative_bonus": ch["initiative_bonus"],
        "current_hp": ch.get("current_hp"),
        "temp_hp": ch.get("temp_hp"),
        "avatar_hash": _image_hash(ch.get("avatar_path")),
        "image_hash": _image_hash(ch.get("image_path")),
    }
    for key, value in (ch.get("stat_block") or {}).items():
        snapshot[f"stat_block.{key}"] = value
    for key, value in (ch.get("play_state") or {}).items():
        snapshot[f"play_state.{key}"] = value
    return snapshot


def record_revision(conn, char: dict, author: str, restored_from: Optional[int] = None) -> int:
    """A new version of this character in character_revisions; characters.rev then points at it.
    author is "spieler" or "kampagnenbuch"; restored_from the rev a restore went back to."""
    rev = char["rev"] + 1
    conn.execute(
        "INSERT INTO character_revisions (sync_uid, rev, created_at, author, snapshot, restored_from) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (char["sync_uid"], rev, _now(), author, json.dumps(character_snapshot(char)), restored_from),
    )
    conn.execute("UPDATE characters SET rev = ? WHERE id = ?", (rev, char["id"]))
    _thin_out(conn, char["sync_uid"], rev)
    return rev


KEEP_ALL_DAYS = 90


def _thin_out(conn, sync_uid: str, newest: int) -> None:
    """Of versions older than KEEP_ALL_DAYS only the last of each day stays, plus the very first one,
    snapshots, and versions a restore refers to."""
    cutoff = (datetime.now() - timedelta(days=KEEP_ALL_DAYS)).isoformat()
    conn.execute(
        "DELETE FROM character_revisions WHERE sync_uid = :uid AND rev > 1 AND rev < :newest AND label IS NULL "
        "AND created_at < :cutoff "
        "AND rev NOT IN (SELECT MAX(rev) FROM character_revisions WHERE sync_uid = :uid GROUP BY substr(created_at, 1, 10)) "
        "AND rev NOT IN (SELECT restored_from FROM character_revisions WHERE sync_uid = :uid AND restored_from IS NOT NULL)",
        {"uid": sync_uid, "newest": newest, "cutoff": cutoff})


LABEL_MAX = 80


def set_label(conn, sync_uid: str, rev: int, label: str, by: str) -> None:
    """Makes a version a snapshot. One that has a name already (end of a session, and the player keeps the
    same state) gets both."""
    label = label.strip()[:LABEL_MAX]
    if not label:
        raise HTTPException(400, t("Der Schnappschuss braucht einen Namen."))
    row = conn.execute("SELECT label FROM character_revisions WHERE sync_uid = ? AND rev = ?", (sync_uid, rev)).fetchone()
    if row is None:
        raise HTTPException(404, "revision not found")
    names = row["label"].split(" · ") if row["label"] else []
    if label not in names:
        conn.execute("UPDATE character_revisions SET label = ?, label_by = ? WHERE sync_uid = ? AND rev = ?",
                     (" · ".join([*names, label]), by, sync_uid, rev))


def apply_snapshot(snapshot: dict) -> tuple[dict, dict, dict]:
    """The inverse of character_snapshot: columns, stat_block and play_state sorted back apart.
    The picture checksums are left out: push() handles them, a restore keeps the current pictures (the
    file of an old one is gone)."""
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


# Same normalization as the Kampagnenbuch's char_sync.py: a library reference carries this database's own
# id (class_ref, a feat, a spell_list/inventory entry's id/item_id), so two otherwise-identical values
# would show up as "changed" on every comparison. Stripped here too, for a readable Verlauf.
_REF_ID_KEYS = {"id", "item_id"}


def _normalized(value):
    if isinstance(value, dict):
        drop_id = bool(_REF_ID_KEYS & value.keys()) and "name" in value
        return {k: _normalized(v) for k, v in value.items() if not (drop_id and k in _REF_ID_KEYS)}
    if isinstance(value, list):
        return [_normalized(v) for v in value]
    return value


def _equal(a, b) -> bool:
    return _normalized(a) == _normalized(b)


def _label(key: str) -> str:
    """Readable label for the Verlauf's diff summary; anything else falls back to its raw key. Each entry
    calls t() on its own literal string (not a plain-string dict) so tools/check-i18n.py, which only finds
    literal t(...) calls, catches it."""
    return {
        "name": t("Name"), "max_hp": t("TP (maximal)"), "ac": t("RK"), "initiative_bonus": t("Initiative-Bonus"),
        "current_hp": t("TP"), "temp_hp": t("Temporäre TP"), "level": t("Stufe"),
        "class_ref": t("Klasse"), "class_key": t("Klasse"), "char_class": t("Klasse"),
        "subclass_ref": t("Unterklasse"), "subclass": t("Unterklasse"), "race_ref": t("Volk"), "race": t("Volk"),
        "background_ref": t("Hintergrund"), "background": t("Hintergrund"), "feats": t("Talente"),
        "fighting_styles": t("Kampfstil"), "spell_list": t("Zauber"), "abilities": t("Attribute"),
        "xp": t("Erfahrungspunkte"), "skill_prof": t("Fertigkeiten"), "skill_expertise": t("Expertise"),
        "save_prof": t("Rettungswürfe"), "attacks": t("Angriffe"), "coins": t("Münzen"),
        "equipment": t("Ausrüstung"), "languages": t("Sprachen"), "alignment": t("Gesinnung"),
        "inspiration": t("Inspiration"), "speed": t("Bewegungsrate"), "personality": t("Persönlichkeit"),
        "ideals": t("Ideale"), "bonds": t("Bindungen"), "flaws": t("Makel"), "features": t("Merkmale"),
        "factions": t("Fraktionen"), "relationships": t("Beziehungen"), "inventory": t("Inventar"),
        "equipped": t("Angelegt"), "ammo": t("Munition"), "rations": t("Rationen"),
        "slots_used": t("Zauberplätze"), "pact_used": t("Paktplätze"), "hd_used": t("Verbrauchte Trefferwürfel"),
        "res_used": t("Verbrauchte Fähigkeiten"), "concentration": t("Konzentration"),
        "ability_base": t("Attribute"), "ability_choice": t("Attribute"), "speed_ft": t("Bewegungsrate"),
        "speed_adjust": t("Bewegungsrate (Anpassung)"), "initiative_adjust": t("Initiative-Bonus"),
        "ac_adjust": t("RK (Anpassung)"), "mage_armor": t("Magierrüstung"), "passive_perception": t("Passive Wahrnehmung"),
        "proficiencies": t("Übung mit Rüstungen, Waffen, Werkzeugen"), "spells": t("Notizen zu Zaubern"),
        "appearance": t("Aussehen"), "backstory": t("Hintergrundgeschichte"), "motivation": t("Motivation"),
        "age": t("Alter"), "height": t("Körpergrösse"), "weight": t("Gewicht"), "eyes": t("Augen"), "hair": t("Haare"),
        "skin": t("Haut"),
    }.get(key.split(".", 1)[-1], key.split(".", 1)[-1])


# Stored twice or calculated from another field: only named when nothing else changed.
_DERIVED = {"stat_block." + k for k in (
    "class_key", "char_class", "subclass", "race", "background", "ability_base", "ability_choice", "speed_ft",
    "passive_perception", "initiative_adjust")}


def _ref_name(value) -> str:
    text = str(value.get("name") or "?") if isinstance(value, dict) else "–" if value in (None, "") else str(value)
    return text if len(text) <= 60 else text[:59] + "…"


def _describe_change(key: str, old, new) -> str:
    label = _label(key)
    if isinstance(old, list) or isinstance(new, list):
        added = {_ref_name(v) for v in (new or [])} - {_ref_name(v) for v in (old or [])}
        removed = {_ref_name(v) for v in (old or [])} - {_ref_name(v) for v in (new or [])}
        parts = [f"+{n}" for n in sorted(added)] + [f"-{n}" for n in sorted(removed)]
        return f"{label}: {', '.join(parts)}" if parts and "+?" not in parts and "-?" not in parts \
            else f"{label} " + t("geändert")
    if any(isinstance(v, dict) and not v.get("name") for v in (old, new)):
        return f"{label} " + t("geändert")
    return f"{label}: {_ref_name(old)} → {_ref_name(new)}"


_MISSING = object()


def diff_summary(previous: Optional[dict], current: dict) -> list[str]:
    """What changed from one snapshot to the next, as a short readable list ("TP: 23 → 18", "Zauber:
    +Feuerball") - the same by-name comparison as the Kampagnenbuch's merge(), used for a diff here
    instead. previous=None (the character's first version) just says so."""
    if previous is None:
        return [t("Charakter erstellt")]
    keys = changed_fields(previous, current)
    return list(dict.fromkeys(_describe_change(key, previous.get(key), current.get(key))
                              for key in [k for k in keys if k not in _DERIVED] or keys))


def changed_fields(previous: dict, current: dict) -> list[str]:
    """The fields that differ, without the pictures (a version keeps only their checksum)."""
    return [key for key in sorted(set(previous) | set(current)) if key not in PICTURES
            and not _equal(previous.get(key, _MISSING), current.get(key, _MISSING))]


# The parts of a character that can be restored on their own. Fields that belong together (a class is
# class_key, class_ref and char_class) are always in the same one; whatever is not listed is part of
# "sheet", or of "used" if it is in the play state.
_AREA_FIELDS = {
    "person": {"name", *("stat_block." + k for k in (
        "alignment", "personality", "ideals", "bonds", "flaws", "factions", "relationships", "age", "height", "weight",
        "eyes", "skin", "hair", "appearance", "backstory", "motivation"))},
    "spells": {"stat_block.spell_list", "stat_block.spells"},
    "inventory": {"play_state.inventory", "play_state.equipped", "play_state.ammo", "play_state.rations",
                  "stat_block.equipment", "stat_block.equipped", "stat_block.coins", "stat_block.attacks"},
    "hp": {"current_hp", "temp_hp"},
}


def _area(key: str) -> str:
    return next((area for area, keys in _AREA_FIELDS.items() if key in keys),
                "used" if key.startswith("play_state.") else "sheet")


def compare(current: dict, other: dict) -> list[dict]:
    """What restoring `other` would change, by area: label, the fields and a readable line per change."""
    labels = {"sheet": t("Klasse, Stufe und Werte"), "spells": t("Zauber"), "inventory": t("Inventar und Geld"),
              "hp": t("Trefferpunkte"), "used": t("Verbrauchtes (Zauberplätze, Fähigkeiten)"),
              "person": t("Name und Beschreibung")}
    out = []
    for area, label in labels.items():
        fields = [k for k in changed_fields(current, other) if _area(k) == area]
        if fields:
            part = lambda snapshot: {k: snapshot[k] for k in fields if k in snapshot}
            out.append({"key": area, "label": label, "fields": fields, "changes": diff_summary(part(current), part(other))})
    return out


GROUP_MINUTES = 15


def _is_play(key: str) -> bool:
    return key in ("current_hp", "temp_hp") or key.startswith("play_state.")


def history(conn, sync_uid: str) -> list[dict]:
    """The versions of a character, newest first, each with who made it, its snapshot name and what changed
    since the one before. Clicks while playing (HP, spell slots) by the same side within GROUP_MINUTES are
    one entry of `count` versions; previous_rev is the version right before the newest of them."""
    rows = conn.execute("SELECT rev, created_at, author, snapshot, restored_from, label, label_by "
                        "FROM character_revisions WHERE sync_uid = ? ORDER BY rev", (sync_uid,)).fetchall()
    entries: list[dict] = []
    before = None  # the snapshot of the previous row
    for r in rows:
        snapshot = json.loads(r["snapshot"])
        play = before is not None and r["restored_from"] is None and all(map(_is_play, changed_fields(before, snapshot)))
        at = datetime.fromisoformat(r["created_at"])
        last = entries[-1] if entries else None
        if (play and last["play"] and not last["label"] and last["author"] == r["author"]
                and at - last["since"] <= timedelta(minutes=GROUP_MINUTES)):
            entry = {**entries.pop(), "count": last["count"] + 1}
        else:
            entry = {"play": play, "since": at, "from": before, "count": 1}
        entries.append({**entry, "previous_rev": last["rev"] if last else None, "to": snapshot,
                        **{k: r[k] for k in ("rev", "created_at", "author", "label", "label_by")}})
        before = snapshot
    def summary(old: Optional[dict], new: dict) -> list[str]:
        picture = old is not None and any(old.get(k) != new.get(k) for k in PICTURES)
        return (diff_summary(old, new) + ([t("Bild geändert")] if picture else [])
                or [t("Keine Änderung am Charakterblatt")])

    return [{"summary": summary(e["from"], e["to"]),
             **{k: e[k] for k in ("rev", "created_at", "author", "label", "label_by", "count", "previous_rev")}}
            for e in reversed(entries)]


def revision(conn, sync_uid: str, rev: int) -> dict:
    """The snapshot of one version, or 404."""
    row = conn.execute("SELECT snapshot FROM character_revisions WHERE sync_uid = ? AND rev = ?", (sync_uid, rev)).fetchone()
    if row is None:
        raise HTTPException(404, "revision not found")
    return json.loads(row["snapshot"])


def _now() -> str:
    return datetime.now().isoformat(timespec="microseconds")


# ---------- the interface for the Kampagnenbuch ----------

router = APIRouter(prefix="/api/sync/{campaign_token}")

SyncKey = Header(None, alias="X-Sync-Key")

# A brake against trying out keys: only a few failed attempts per campaign token per minute. Enough for
# home use (one process, no cluster); no reason for more than this.
_FAILED_ATTEMPTS: dict[str, list[float]] = {}
MAX_ATTEMPTS = 10
WINDOW_SECONDS = 60


def _check_rate_limit(token: str) -> None:
    now = time.monotonic()
    recent = [a for a in _FAILED_ATTEMPTS.get(token, []) if now - a < WINDOW_SECONDS]
    _FAILED_ATTEMPTS[token] = recent
    if len(recent) >= MAX_ATTEMPTS:
        raise HTTPException(429, t("Zu viele falsche Schlüssel, bitte kurz warten."))


def _record_failure(token: str) -> None:
    _FAILED_ATTEMPTS.setdefault(token, []).append(time.monotonic())


def _synced_campaign(conn, token: str, key: Optional[str]) -> dict:
    _check_rate_limit(token)
    row = conn.execute("SELECT * FROM campaigns WHERE token = ?", (token,)).fetchone()
    if row is None:
        _record_failure(token)
        raise HTTPException(404, t("Unbekannter oder abgelaufener Link."))
    c = row_to_dict(row)
    if not c.get("sync_key_hash"):
        raise HTTPException(403, t("Für diese Kampagne ist kein Abgleich eingerichtet."))
    if not (key and verify_password(key, c["sync_key_hash"])):
        _record_failure(token)
        raise HTTPException(401, t("Falscher Schlüssel."))
    return c


@router.get("/heads")
def heads(campaign_token: str, key: Optional[str] = SyncKey):
    """sync_uid → rev per character of the campaign, plus the picture checksums (GET heads, step 1 of the sync)."""
    with get_conn() as conn:
        c = _synced_campaign(conn, campaign_token, key)
        rows = conn.execute("SELECT * FROM characters WHERE campaign_id = ?", (c["id"],)).fetchall()
        return [
            {"sync_uid": ch["sync_uid"], "name": ch["name"], "rev": ch["rev"], "status": ch["status"],
             "avatar_hash": _image_hash(ch["avatar_path"]), "image_hash": _image_hash(ch["image_path"])}
            for ch in (row_to_dict(r) for r in rows)
        ]


def _restores_behind_kampagnenbuch(conn, sync_uid: str) -> list[dict]:
    """Every restore that undid a version of the Kampagnenbuch: its rev and time, and the time of the
    version it went back to. All of them, as the player may have saved again since - the Kampagnenbuch
    picks those newer than the rev it knows."""
    return [row_to_dict(r) for r in conn.execute(
        "SELECT r.rev, r.created_at, old.created_at AS restored_at FROM character_revisions r "
        "JOIN character_revisions old ON old.sync_uid = r.sync_uid AND old.rev = r.restored_from "
        "WHERE r.sync_uid = ? AND EXISTS (SELECT 1 FROM character_revisions k WHERE k.sync_uid = r.sync_uid "
        "AND k.author = 'kampagnenbuch' AND k.rev > r.restored_from AND k.rev < r.rev) ORDER BY r.rev",
        (sync_uid,))]


@router.get("/characters")
def characters(campaign_token: str, uids: str, key: Optional[str] = SyncKey):
    """The snapshots of the named characters, in the shape of character_revisions. uids is comma-separated,
    each entry "sync_uid" (newest version) or "sync_uid:rev" (for the base of a three-way merge); an
    unknown or foreign sync_uid/rev is simply left out of the result. restores: see
    _restores_behind_kampagnenbuch."""
    with get_conn() as conn:
        c = _synced_campaign(conn, campaign_token, key)
        out = []
        for part in uids.split(","):
            part = part.strip()
            if not part:
                continue
            uid, _, rev_part = part.partition(":")
            char = conn.execute("SELECT rev FROM characters WHERE sync_uid = ? AND campaign_id = ?",
                                (uid, c["id"])).fetchone()
            if char is None:
                continue
            rev = int(rev_part) if rev_part else char["rev"]
            row = conn.execute("SELECT sync_uid, rev, created_at, author, snapshot FROM character_revisions "
                               "WHERE sync_uid = ? AND rev = ?", (uid, rev)).fetchone()
            if row is None:
                continue
            d = row_to_dict(row)
            d["snapshot"] = json.loads(d["snapshot"])
            d["restores"] = _restores_behind_kampagnenbuch(conn, uid)
            out.append(d)
        return out


def _synced_character(conn, campaign: dict, sync_uid: str) -> dict:
    row = conn.execute("SELECT * FROM characters WHERE sync_uid = ? AND campaign_id = ?",
                       (sync_uid, campaign["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "character not found")
    return row_to_dict(row)


@router.get("/history")
def sync_history(campaign_token: str, uid: str, key: Optional[str] = SyncKey):
    with get_conn() as conn:
        char = _synced_character(conn, _synced_campaign(conn, campaign_token, key), uid)
        return history(conn, char["sync_uid"])


@router.get("/compare")
def sync_compare(campaign_token: str, uid: str, rev: int, key: Optional[str] = SyncKey):
    """What going back from the newest version to this one would change, by area."""
    with get_conn() as conn:
        char = _synced_character(conn, _synced_campaign(conn, campaign_token, key), uid)
        return compare(revision(conn, uid, char["rev"]), revision(conn, uid, rev))


class SyncSnapshotIn(BaseModel):
    sync_uid: str
    label: str
    snapshot: dict


def _same_state(a: dict, b: dict) -> bool:
    def filled(s: dict) -> dict:
        return {**s, "temp_hp": s.get("temp_hp") or 0,
                "current_hp": s.get("max_hp") if s.get("current_hp") is None else s["current_hp"]}
    return not changed_fields(filled(a), filled(b))


@router.post("/snapshot")
def sync_snapshot(campaign_token: str, body: SyncSnapshotIn, key: Optional[str] = SyncKey):
    """Keeps a state of the Kampagnenbuch under a name (the end of a session). Normally it was just pushed
    and the version only gets the label. One that never arrived as such (the session ended without a
    connection, or the player had changed something too) is added as a version of its own, followed by
    the current state again, which so stays the newest. rev/base_rev: the newest version now and before."""
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        char = _synced_character(conn, _synced_campaign(conn, campaign_token, key), body.sync_uid)
        head = conn.execute("SELECT author, snapshot FROM character_revisions WHERE sync_uid = ? AND rev = ?",
                            (char["sync_uid"], char["rev"])).fetchone()
        rows = conn.execute("SELECT rev, snapshot FROM character_revisions WHERE sync_uid = ? ORDER BY rev DESC LIMIT 50",
                            (char["sync_uid"],))
        rev = next((r["rev"] for r in rows if _same_state(json.loads(r["snapshot"]), body.snapshot)), None)
        newest = char["rev"]
        if rev is None:
            rev, newest = newest + 1, newest + 2
            conn.executemany(
                "INSERT INTO character_revisions (sync_uid, rev, created_at, author, snapshot) VALUES (?, ?, ?, ?, ?)",
                [(char["sync_uid"], rev, _now(), "kampagnenbuch", json.dumps(body.snapshot)),
                 (char["sync_uid"], newest, _now(), head["author"], head["snapshot"])])
            conn.execute("UPDATE characters SET rev = ? WHERE id = ?", (newest, char["id"]))
        set_label(conn, char["sync_uid"], rev, body.label, "kampagnenbuch")
    return {"rev": newest, "base_rev": char["rev"], "labelled": rev}


@router.get("/content")
def content_state(campaign_token: str, key: Optional[str] = SyncKey):
    """Which content pack is loaded here, for the Kampagnenbuch's hint that its library has moved on:
    fingerprint is the one its export carried (admin.py)."""
    with get_conn() as conn:
        _synced_campaign(conn, campaign_token, key)
        settings = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM app_settings")}
    return {k: settings.get(f"content_{k}") for k in ("uploaded_at", "source", "fingerprint")}


class PushIn(BaseModel):
    sync_uid: str
    base_rev: int
    snapshot: dict


@router.post("/push")
def push(campaign_token: str, body: PushIn, key: Optional[str] = SyncKey):
    """Takes over a state from the Kampagnenbuch: only when base_rev is the newest version here, else 409
    (like a rejected `git push` - the Kampagnenbuch then fetches the newer version and tries again).
    A new picture was uploaded before (POST image) and is named by its checksum; null takes the picture
    away, a checksum left out leaves it."""
    with get_conn() as conn:
        c = _synced_campaign(conn, campaign_token, key)
        row = conn.execute("SELECT * FROM characters WHERE sync_uid = ? AND campaign_id = ?",
                           (body.sync_uid, c["id"])).fetchone()
        if row is None:
            raise HTTPException(404, "character not found")
        char = row_to_dict(row)
        if char["rev"] != body.base_rev:
            raise HTTPException(409, t("Der Charakter wurde inzwischen anderswo geändert."))
        fields, stat_block, play_state = apply_snapshot(body.snapshot)
        new_values = {
            "name": fields.get("name", char["name"]),
            "max_hp": fields.get("max_hp", char["max_hp"]),
            "ac": fields.get("ac", char["ac"]),
            "initiative_bonus": fields.get("initiative_bonus", char["initiative_bonus"]),
            "current_hp": fields.get("current_hp", char["current_hp"]),
            "temp_hp": fields.get("temp_hp", char["temp_hp"]) or 0,
        }
        conn.execute(
            "UPDATE characters SET name = ?, max_hp = ?, ac = ?, initiative_bonus = ?, current_hp = ?, "
            "temp_hp = ?, stat_block = ?, play_state = ?, updated_at = ?, state_updated_at = ? WHERE id = ?",
            (*new_values.values(), json.dumps(stat_block), json.dumps(play_state), _now(), _now(), char["id"]),
        )
        pictures = _take_pictures(conn, c["id"], char, body.snapshot)
        ch = {**char, **new_values, **pictures, "stat_block": stat_block, "play_state": play_state}
        ch["rev"] = record_revision(conn, ch, "kampagnenbuch")
        return ch


class CreateIn(BaseModel):
    sync_uid: str
    player_name: Optional[str] = None
    snapshot: dict


@router.post("/create")
def create(campaign_token: str, body: CreateIn, key: Optional[str] = SyncKey):
    """A character the Kampagnenbuch has and this side doesn't, made here at the DM's request. "fertig", as
    it is in play already; pictures as with push()."""
    fields, stat_block, play_state = apply_snapshot(body.snapshot)
    with get_conn() as conn:
        c = _synced_campaign(conn, campaign_token, key)
        if conn.execute("SELECT 1 FROM characters WHERE sync_uid = ?", (body.sync_uid,)).fetchone():
            raise HTTPException(409, t("Diesen Charakter gibt es hier schon."))
        max_hp = fields.get("max_hp") or 1
        current_hp = fields.get("current_hp")
        cur = conn.execute(
            "INSERT INTO characters (campaign_id, player_name, name, status, max_hp, ac, initiative_bonus, current_hp, "
            "temp_hp, stat_block, play_state, updated_at, state_updated_at, sync_uid) "
            "VALUES (?, ?, ?, 'fertig', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (c["id"], body.player_name, fields.get("name") or "?", max_hp, fields.get("ac") or 10,
             fields.get("initiative_bonus") or 0, max_hp if current_hp is None else current_hp,
             fields.get("temp_hp") or 0, json.dumps(stat_block), json.dumps(play_state), _now(), _now(), body.sync_uid))
        row = row_to_dict(conn.execute("SELECT * FROM characters WHERE id = ?", (cur.lastrowid,)).fetchone())
        ch = {**row, **_take_pictures(conn, c["id"], row, body.snapshot), "stat_block": stat_block, "play_state": play_state}
        return {"rev": record_revision(conn, ch, "kampagnenbuch")}


# ---------- pictures: fetched (the Kampagnenbuch downloads a changed checksum) or uploaded (before a
# push with a changed checksum can use it) ----------

# More than a player may upload (player.py): the Kampagnenbuch has no limit for portraits and doesn't make
# them smaller. One larger still stays there.
PICTURE_MAX = 10 * 1024 * 1024


_HASH_RE = re.compile(r"^[0-9a-f]{64}$")  # a sha256 hexdigest; also the basis for the glob() below


def _find_image(conn, campaign_id: int, image_hash: str):
    """The file with this checksum: uploaded for a push, or a picture of a character of the campaign."""
    if not _HASH_RE.match(image_hash):
        return None
    uploaded = next(iter(UPLOAD_DIR.glob(f"sync-{image_hash}.*")), None)
    if uploaded is not None:
        return uploaded
    for r in conn.execute("SELECT avatar_path, image_path FROM characters WHERE campaign_id = ?", (campaign_id,)):
        for path in (r["avatar_path"], r["image_path"]):
            if path and _image_hash(path) == image_hash:
                return UPLOAD_DIR / path.rsplit("/", 1)[-1]
    return None


def _take_pictures(conn, campaign_id: int, char: dict, snapshot: dict) -> dict:
    """Gives the character the pictures of a pushed snapshot; returns the changed columns. Each gets a file
    of its own, as replacing or deleting a picture deletes its file (player.py)."""
    changed, done_with = {}, []
    for key, col in PICTURES.items():
        if key not in snapshot or snapshot[key] == _image_hash(char[col]):
            continue
        changed[col] = None
        if snapshot[key]:
            source = _find_image(conn, campaign_id, str(snapshot[key]))
            if source is None:
                raise HTTPException(422, "picture not uploaded")
            name = f"{uuid4().hex}{source.suffix}"
            shutil.copyfile(source, UPLOAD_DIR / name)
            changed[col] = f"/uploads/{name}"
            if source.name.startswith("sync-"):
                done_with.append(source)
        if char[col]:
            done_with.append(UPLOAD_DIR / char[col].rsplit("/", 1)[-1])
        conn.execute(f"UPDATE characters SET {col} = ? WHERE id = ?", (changed[col], char["id"]))
    for file in done_with:
        file.unlink(missing_ok=True)
    return changed


def _image_response(file) -> Response:
    ext = file.suffix.lstrip(".").lower()
    return Response(file.read_bytes(), media_type=f"image/{'jpeg' if ext == 'jpg' else ext}")


@router.get("/image/{image_hash}")
def get_image(campaign_token: str, image_hash: str, key: Optional[str] = SyncKey):
    with get_conn() as conn:
        c = _synced_campaign(conn, campaign_token, key)
        file = _find_image(conn, c["id"], image_hash)
    if file is None:
        raise HTTPException(404, "image not found")
    return _image_response(file)


@router.post("/image")
async def upload_image(campaign_token: str, filename: str, request: Request, key: Optional[str] = SyncKey):
    """Stores the picture under its checksum (the same bytes land only once); a later push whose
    avatar_hash/image_hash names that checksum takes it over."""
    data = await request.body()
    ext = (filename or "").rsplit(".", 1)[-1].lower()
    if ext not in IMAGE_EXTS:
        raise HTTPException(400, f"unsupported image type: {ext}")
    if len(data) > PICTURE_MAX:
        raise HTTPException(413, t("Das Bild ist zu gross (höchstens {mb} MB).", mb=PICTURE_MAX // (1024 * 1024)))
    with get_conn() as conn:
        _synced_campaign(conn, campaign_token, key)
    image_hash = hashlib.sha256(data).hexdigest()
    path = UPLOAD_DIR / f"sync-{image_hash}.{ext}"
    if not path.is_file():
        path.write_bytes(data)
    return {"hash": image_hash}
