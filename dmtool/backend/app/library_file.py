"""The library as a file: chosen entries of any area in one JSON file, to keep, to pass on, or to bring
into another Kampagnenbuch through the import window (library_import.py). Nothing is lost on the way.

  {"format": "wyrmdesk-bibliothek", "format_version": 1, "wyrmdesk": "<version>", "name": …, "created": …,
   "entries": {"monsters": [{…}], "items": […], "spells": […], "classes": […], …},
   "translations": {"lines": [[English, German], …], "fixed": [[English, German], …]},
   "images": {"1": {"type": "png", "data": "<base64>"}}}

An entry holds the columns of its table under their names, empty ones left out: what the create routes
take, plus source, verified (only if false), stat_block_en and image (a key of "images"). Only the name
is needed, for a monster max_hp and ac too, for a subclass its parent; so such a file can be written by
hand as well.
"""
import base64
import binascii
import json
import re
from collections import OrderedDict
from datetime import date
from typing import Iterator
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ValidationError

from . import char_options, translate
from .campaign_file import _slug
from .combat.db import AVATAR_DIR
from .db import IMAGE_EXTS, UPLOAD_DIR, get_conn
from .i18n import t as _t
from .library import CustomItemIn, CustomMonsterIn, CustomSpellIn
from .version import VERSION

router = APIRouter()

KINDS = ("monsters", "items", "spells", *char_options.KINDS)
TABLES = {"monsters": "custom_monsters", "items": "custom_items", "spells": "custom_spells"}
MODELS = {"monsters": CustomMonsterIn, "items": CustomItemIn, "spells": CustomSpellIn}
FIELDS = {
    "monsters": ("name", "max_hp", "ac", "initiative_bonus", "challenge_rating", "notes", "stat_block", "creature_type"),
    "items": ("name", "item_type", "rarity", "requires_attunement", "desc", "stat_block", "notes"),
    "spells": ("name", "school", "level_int", "dnd_class", "casting_time", "range", "components", "material",
               "duration", "concentration", "ritual", "higher_level", "desc", "notes"),
}
OPTION_FIELDS = ("name", "name_en", "parent", "is_2024", "data", "desc", "notes")

FORMAT = "wyrmdesk-bibliothek"
FORMAT_VERSION = 1
MAX_FILE = 200 * 1024 * 1024
ORIGIN = "Importiert"  # how an import's own line in the notes begins

_FLAGS = ("requires_attunement", "concentration", "ritual", "is_2024")
_JSON = ("stat_block", "stat_block_en", "data")
_SOURCE = re.compile(r"[a-z0-9_]{1,20}")
_IMAGE = re.compile(r"/(uploads|avatars)/([A-Za-z0-9][A-Za-z0-9._-]*)$")
# Lists of {name, desc, …} the sheets walk through; anything else in their place would break a page.
_LISTS = ("special_abilities", "actions", "bonus_actions", "reactions", "legendary_actions", "features", "traits", "benefits")


def table(kind: str) -> str:
    return TABLES.get(kind, "char_options")


def fields(kind: str) -> tuple:
    return FIELDS.get(kind, OPTION_FIELDS)


def is_option(kind: str) -> bool:
    return kind in char_options.KINDS


# ---------- export ----------

class ExportIn(BaseModel):
    entries: dict[str, list[int]]  # area -> ids
    name: str = ""
    images: bool = True
    notes: bool = True  # the DM's own notes; where an entry comes from always goes along


# What to export, under a token: the file itself is a plain download address, which the native app's
# window can save too, and thousands of ids are too much for one.
_asked: "OrderedDict[str, ExportIn]" = OrderedDict()


@router.post("/api/library/file")
def prepare_export(body: ExportIn):
    if any(kind not in KINDS for kind in body.entries):
        raise HTTPException(404, "unknown category")
    if not any(body.entries.values()):
        raise HTTPException(400, _t("Nichts ausgewählt."))
    token = uuid4().hex
    _asked[token] = body
    while len(_asked) > 10:
        _asked.popitem(last=False)
    return {"url": f"/api/library/file/{token}"}


@router.get("/api/library/file/{token}")
def download_export(token: str):
    body = _asked.get(token)
    if body is None:
        raise HTTPException(410, _t("Dieser Download ist abgelaufen. Bitte nochmals exportieren."))
    with get_conn() as conn:
        data = build(conn, body)
    filename = f"{_slug(body.name) if body.name.strip() else 'bibliothek'}-{date.today().isoformat()}.wyrmdesk.json"
    return Response(json.dumps(data, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def build(conn, body: ExportIn) -> dict:
    memory = _Lines(conn)
    entries: dict[str, list[dict]] = {}
    images: dict[str, dict] = {}
    for kind in KINDS:
        wanted = set(body.entries.get(kind, ()))
        if not wanted:
            continue
        where, args = (" WHERE kind = ?", (kind,)) if is_option(kind) else ("", ())
        out = entries.setdefault(kind, [])
        for row in conn.execute(f"SELECT * FROM {table(kind)}{where} ORDER BY name COLLATE NOCASE, id", args):
            if row["id"] not in wanted:
                continue
            e = _entry(kind, dict(row), body.notes)
            memory.add(kind, e)
            image = _read_image(row["avatar_path"]) if body.images and not is_option(kind) and kind != "spells" else None
            if image:
                e["image"] = str(len(images) + 1)
                images[e["image"]] = image
            out.append(e)
    return {"format": FORMAT, "format_version": FORMAT_VERSION, "wyrmdesk": VERSION, "name": body.name.strip(),
            "created": date.today().isoformat(), "entries": entries,
            "translations": {"lines": list(memory.lines.items()), "fixed": list(memory.fixed.items())}, "images": images}


def _entry(kind: str, row: dict, notes: bool) -> dict:
    out = {}
    for key in (*fields(kind), "stat_block_en"):
        value = row.get(key)
        if key in _JSON and value:
            value = json.loads(value)
        elif key in _FLAGS:
            value = bool(value) or None
        if value not in (None, {}):
            out[key] = value
    if not notes and "notes" in out:
        first = out.pop("notes").strip().split("\n")[0]
        if first.startswith(ORIGIN):
            out["notes"] = first
    if row["source"] != "custom":
        out["source"] = row["source"]
    if kind == "monsters" and not row["verified"]:
        out["verified"] = False
    return out


def _read_image(address: str | None) -> dict | None:
    m = _IMAGE.search(address or "")
    path = m and (UPLOAD_DIR if m.group(1) == "uploads" else AVATAR_DIR) / m.group(2)
    ext = m and m.group(2).rsplit(".", 1)[-1].lower()
    if not path or ext not in IMAGE_EXTS or not path.is_file():
        return None
    return {"type": ext, "data": base64.b64encode(path.read_bytes()).decode()}


class _Lines:
    """The translations the exported entries use. Monsters need none: their German text is their own."""

    def __init__(self, conn):
        self.memory = translate.Memory(conn)
        self.lines: dict[str, str] = {}
        self.fixed: dict[str, str] = {}

    def add(self, kind: str, entry: dict) -> None:
        texts = {"monsters": lambda e: [], "items": translate._item_texts, "spells": translate._spell_texts}.get(
            kind, translate._option_texts)(entry)
        for text in texts:
            german = self.memory.manual.get(translate._manual_hash(text))
            if german is not None:
                self.fixed[text] = german
            for line in translate.split_text(text)[1]:
                german = self.memory.lines.get(translate._hash(line))
                if german is not None:
                    self.lines[line] = german


# ---------- reading one ----------

def read(text: str) -> dict:
    """{name, entries: [{kind, body, source, verified, extra, image}], pairs, fixed, unreadable: [names]}.
    The file may come from anyone: what does not have the form of an entry is left out."""
    try:
        data = json.loads(text)
    except ValueError:
        raise HTTPException(400, _t("Die Datei ist beschädigt (kein gültiges JSON)."))
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("entries"), dict):
        raise HTTPException(400, _t("Das ist keine Bibliotheksdatei aus Wyrmdesk."))
    version = data.get("format_version", 1)
    if not isinstance(version, int) or version > FORMAT_VERSION:
        raise HTTPException(400, _t("Die Datei stammt aus einer neueren Version von Wyrmdesk ({version}). Bitte zuerst Wyrmdesk aktualisieren.",
                                    version=str(data.get("wyrmdesk") or "?")))
    images = data.get("images") if isinstance(data.get("images"), dict) else {}
    entries, unreadable = [], []
    for kind, rows in data["entries"].items():
        for raw in rows if isinstance(rows, list) else [rows]:
            entry = _read_entry(kind, raw, images)
            if entry is None:
                name = raw.get("name") if isinstance(raw, dict) else None
                unreadable.append(name if isinstance(name, str) and name.strip() else str(kind))
            else:
                entries.append(entry)
    lines = data.get("translations") if isinstance(data.get("translations"), dict) else {}
    return {"name": str(data.get("name") or "").strip()[:200], "entries": entries, "unreadable": unreadable,
            "pairs": list(_pairs(lines.get("lines"))), "fixed": list(_pairs(lines.get("fixed")))}


def _pairs(rows) -> Iterator[tuple[str, str]]:
    for r in rows if isinstance(rows, list) else ():
        if isinstance(r, list) and len(r) == 2 and all(isinstance(x, str) for x in r):
            yield r[0], r[1]


def _sound(block) -> bool:
    """A stat block or an option's data with lists where the sheets expect them."""
    if block is None:
        return True
    return (isinstance(block, dict) and isinstance(block.get("abilities") or {}, dict)
            and all(isinstance(block.get(k) or [], list) and all(isinstance(x, dict) for x in block.get(k) or []) for k in _LISTS))


def _read_entry(kind: str, raw, images: dict) -> dict | None:
    if kind not in KINDS or not isinstance(raw, dict) or not all(_sound(raw.get(k)) for k in _JSON):
        return None
    body = {k: raw[k] for k in fields(kind) if raw.get(k) is not None}
    try:
        body = MODELS.get(kind, char_options.OptionIn).model_validate(body).model_dump()
    except ValidationError as e:
        # Something needed is missing: the preview says so, and the DM can add it there.
        if any(x["type"] != "missing" for x in e.errors()):
            return None
    source = raw.get("source")
    extra = {"stat_block_en": raw["stat_block_en"]} if kind == "monsters" and raw.get("stat_block_en") else {}
    return {"kind": kind, "body": body, "source": source if isinstance(source, str) and _SOURCE.fullmatch(source) else "custom",
            "verified": raw.get("verified") is not False, "extra": extra,
            "image": _image(images.get(str(raw.get("image")))) if kind in ("monsters", "items") else None}


def _image(raw) -> tuple[str, bytes] | None:
    if not isinstance(raw, dict) or raw.get("type") not in IMAGE_EXTS or not isinstance(raw.get("data"), str):
        return None
    try:
        return raw["type"], base64.b64decode(raw["data"], validate=True)
    except (binascii.Error, ValueError):
        return None
