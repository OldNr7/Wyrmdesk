"""The library's one import: every source (Wyrmdesk-Inhalte, Open5e, D&D Beyond pages, documents) ends
in the same three steps - a preview to choose from, the import, and taking the whole import back.

A source gives candidates, each in the form the library stores ("body": what the entry's form reads and
the create routes take), so the preview can open any of them in that form and one function writes them all.
The preview stays here, in memory, under a token: a whole Open5e category is thousands of entries, and the
page only needs a line of each. What an import changed is kept in library_imports, for "Rückgängig".
"""
import hashlib
import json
import re
import time
from collections import OrderedDict
from pathlib import Path
from typing import Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ValidationError
from starlette.concurrency import run_in_threadpool

from . import (book_import, char_options, content_translate, ddb_import, document_import, document_text, i18n, library_file, open5e,
               translate, wyrmdesk_content)
from .db import UPLOAD_DIR, get_conn
from .i18n import t as _t
from .library import save_image
from .library_file import KINDS, MODELS, ORIGIN, fields, is_option, table

router = APIRouter()

KEEP_PREVIEWS = 5
PREVIEW_SECONDS = 2 * 3600
KEEP_IMPORTS = 20
DOCUMENTS = (".json", ".odt", ".docx", ".txt", ".md")
EXAMPLES = Path(__file__).parent / "import_examples"

_previews: "OrderedDict[str, dict]" = OrderedDict()


def _check_kind(kind: str) -> str:
    if kind not in KINDS:
        raise HTTPException(404, "unknown category")
    return kind


# ---------- candidates ----------

def _candidate(kind: str, body: dict, source: str, origin: str | None = None, is_2024: bool = False,
               verified: bool = True) -> dict:
    """origin: the book or document it comes from, shown in the preview."""
    return {"kind": kind, "body": {k: body.get(k) for k in fields(kind)}, "source": source, "origin": origin,
            "is_2024": bool(is_2024), "verified": verified, "extra": {}, "image": None}


def from_file(entry: dict) -> dict:
    """An entry of a library file (library_file.read): it comes in as it was, its notes and source too."""
    notes = (entry["body"].get("notes") or "").strip().split("\n")[0]
    note = notes if notes.startswith(ORIGIN) else ""
    book = re.search(r"\(([^()]+)\)", note)
    is_2024 = entry["body"].get("is_2024") if is_option(entry["kind"]) else "2024-Regeln" in note
    c = _candidate(entry["kind"], entry["body"], entry["source"], book.group(1) if book else None, is_2024, entry["verified"])
    return {**c, "extra": entry["extra"], "image": entry["image"]}  # extra: columns the entry's form does not have


def from_open5e(kind: str, entry: dict, note: str) -> dict:
    """An entry as open5e.py and char_options.py normalize it, and as the Wyrmdesk-Inhalte hold it."""
    body = {**entry, "notes": note}
    if kind == "monsters":
        body.update(max_hp=entry["hp"], creature_type=entry["type"])
    elif kind == "items":
        body.setdefault("stat_block", None)
    return _candidate(kind, body, "import", entry.get("source_name"), entry.get("is_2024"))


def _missing(kind: str, body: dict) -> tuple[list[str], bool]:
    """What an entry lacks to be useful, and whether it can't be stored at all without it."""
    data = body.get("data") or {}
    sb = body.get("stat_block") or {}
    needed: list[tuple[str, bool]] = [(_t("Name"), bool((body.get("name") or "").strip()))]
    wanted: list[tuple[str, bool]] = []
    if kind == "monsters":
        needed += [(_t("Rüstungsklasse"), body.get("ac") is not None), (_t("Trefferpunkte"), body.get("max_hp") is not None)]
        wanted += [(_t("Attribute"), any(v is not None for v in (sb.get("abilities") or {}).values())),
                   (_t("Aktionen"), bool(sb.get("actions") or sb.get("special_abilities")))]
    elif kind == "items":
        wanted += [(_t("Beschreibung"), bool(body.get("desc")))]
    elif kind == "spells":
        wanted += [(_t("Grad"), body.get("level_int") is not None), (_t("Beschreibung"), bool(body.get("desc")))]
    elif kind == "subclasses":
        needed += [(_t("Klasse"), bool((body.get("parent") or "").strip()))]
        wanted += [(_t("Merkmale"), bool(data.get("features")))]
    elif kind == "classes":
        wanted += [(_t("Merkmale"), bool(data.get("features")))]
    elif kind == "races":
        wanted += [(_t("Merkmale"), bool(data.get("traits")))]
    elif kind == "backgrounds":
        wanted += [(_t("Vorteile"), bool(data.get("benefits")))]
    else:
        wanted += [(_t("Beschreibung"), bool(body.get("desc")))]
    blocked = [label for label, ok in needed if not ok]
    return blocked + [label for label, ok in wanted if not ok], bool(blocked)


def _info(kind: str, body: dict) -> str:
    """One line on what the entry is."""
    data = body.get("data") or {}
    if kind == "monsters":
        parts = [body.get("creature_type"), body.get("challenge_rating") and _t("HG {n}", n=body["challenge_rating"]),
                 body.get("ac") is not None and _t("RK {n}", n=body["ac"]),
                 body.get("max_hp") is not None and _t("TP {n}", n=body["max_hp"])]
    elif kind == "items":
        parts = [body.get("item_type"), body.get("rarity")]
    elif kind == "spells":
        level = body.get("level_int")
        parts = [body.get("school"), None if level is None else _t("Zaubertrick") if level == 0 else _t("Grad {n}", n=level)]
    elif kind == "feats":
        parts = [data.get("feat_type"), data.get("prerequisite")]
    else:
        count = len(data.get("features") or data.get("traits") or data.get("benefits") or [])
        parts = [body.get("parent"), count and (_t("1 Merkmal") if count == 1 else _t("{n} Merkmale", n=count))]
    return " · ".join(str(p) for p in parts if p)


# ---------- what the library has already ----------

def _keys(kind: str, body: dict, is_2024: bool) -> set:
    """What makes two entries the same: the name; for classes, peoples … with the ruleset, and by the
    English name too (char_options.existing_keys)."""
    if is_option(kind):
        return char_options.entry_keys({**body, "is_2024": is_2024})
    name = (body.get("name") or "").strip().lower()
    return {name} if name else set()


def _existing(conn, kind: str) -> dict:
    """Key -> {id, name, source} of the library's entries of this kind."""
    out: dict = {}
    if is_option(kind):
        rows = conn.execute("SELECT id, name, name_en, is_2024, source FROM char_options WHERE kind = ? ORDER BY id", (kind,))
    else:
        rows = conn.execute(f"SELECT id, name, source FROM {table(kind)} ORDER BY id")
    for r in rows:
        r = dict(r)
        entry = {"id": r["id"], "name": r["name"], "source": r["source"]}
        for key in _keys(kind, r, bool(r.get("is_2024"))):
            out.setdefault(key, entry)
    return out


def _lookup(have: dict, keys: set) -> Optional[dict]:
    return next((have[k] for k in sorted(keys) if k in have), None)


# ---------- previews ----------

def _new_preview(source: str, label: str, candidates: list[dict], **more) -> str:
    now = time.monotonic()
    for token in [t for t, p in _previews.items() if now - p["at"] > PREVIEW_SECONDS]:
        del _previews[token]
    token = uuid4().hex
    _previews[token] = {"source": source, "label": label, "candidates": candidates, "pairs": [], "fixed": [], "at": now, **more}
    while len(_previews) > KEEP_PREVIEWS:
        _previews.popitem(last=False)
    return token


def _preview(token: str) -> dict:
    p = _previews.get(token)
    if p is None:
        raise HTTPException(410, _t("Diese Vorschau gibt es nicht mehr. Bitte neu laden."))
    return p


def _row(i: int, c: dict, have: dict) -> dict:
    body = c["body"]
    missing, blocked = _missing(c["kind"], body)
    row = {"i": i, "kind": c["kind"], "name": body.get("name") or "", "info": _info(c["kind"], body), "origin": c["origin"],
           "is_2024": c["is_2024"], "missing": missing, "blocked": blocked, "review": not c["verified"]}
    if is_option(c["kind"]):
        # By ruleset: the DM may change the guessed one of a D&D Beyond page.
        row["rules"] = [_lookup(have, _keys(c["kind"], body, bool(r))) for r in (0, 1)]
        row["existing"] = row["rules"][int(c["is_2024"])]
    else:
        row["existing"] = _lookup(have, _keys(c["kind"], body, c["is_2024"]))
    return row


def _preview_out(conn, token: str) -> dict:
    p = _preview(token)
    have = {kind: _existing(conn, kind) for kind in {c["kind"] for c in p["candidates"]}}
    rows, seen = [], set()
    for i, c in enumerate(p["candidates"]):
        row = _row(i, c, have[c["kind"]])
        keys = {(c["kind"], k) for k in _keys(c["kind"], c["body"], c["is_2024"])}
        row["twin"] = bool(keys & seen)  # the same name came up before in this source
        seen |= keys
        rows.append(row)
    return {"token": token, "source": p["source"], "label": p["label"], "rows": rows}


def _sorted(candidates: list[dict]) -> list[dict]:
    """By name within each area. Stable: of several with one name the source's first stays first."""
    return sorted(candidates, key=lambda c: (KINDS.index(c["kind"]), (c["body"].get("name") or "").strip().lower()))


class PreviewIn(BaseModel):
    source: str  # wyrmdesk | open5e
    kinds: list[str]
    query: str = ""
    srd: bool = True  # open5e: only the official rules


@router.post("/api/library/import/preview")
async def preview_online(body: PreviewIn):
    kinds = [_check_kind(k) for k in body.kinds]
    if not kinds:
        raise HTTPException(400, _t("Wähle mindestens einen Bereich."))
    out, more = [], {}
    if body.source == "wyrmdesk":
        for kind in kinds:
            for entry in await wyrmdesk_content.fetch_kind(kind):
                out.append(from_open5e(kind, entry, _wyrmdesk_note(entry)))
        more["pairs"], more["fixed"] = await wyrmdesk_content.translations()
        label = _t("Wyrmdesk-Inhalte")
    elif body.source == "open5e":
        try:
            for kind in kinds:
                for entry in await _open5e_entries(kind, body.query.strip(), body.srd):
                    out.append(from_open5e(kind, entry, entry.get("notes") or open5e.import_note(entry)))
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, _t("Open5e antwortet nicht. Bitte später nochmals versuchen."))
        label = f"Open5e: {body.query.strip()}" if body.query.strip() else "Open5e"
    else:
        raise HTTPException(400, "unknown source")

    def show() -> dict:
        token = _new_preview(body.source, label, _sorted(out), **more)
        with get_conn() as conn:
            return _preview_out(conn, token)

    return await run_in_threadpool(show)


def _wyrmdesk_note(entry: dict) -> str:
    return wyrmdesk_content.import_note({"source_name": "SRD-Ausrüstung"} if entry.get("equipment") else entry)


async def _open5e_entries(kind: str, query: str, srd: bool) -> list[dict]:
    if is_option(kind):
        entries = await char_options.fetch_kind(kind, srd)
        if not query:
            return entries
        q = query.lower()
        return [e for e in entries if q in (e["name"] or "").lower() or q in (e["name_en"] or "").lower()]
    entries = await (open5e.search_full(kind, query, srd) if query else open5e.fetch_all(kind, srd))
    if kind == "items":
        # Mundane armor and weapons are a list of their own at Open5e.
        q = query.lower()
        entries += [e for e in await open5e.get_srd_equipment() if q in e["name"].lower()]
    return entries


_HTML = re.compile(r"<(?:!doctype|html|body|div|article|meta|section|h1)\b", re.I)


@router.post("/api/library/import/read")
async def preview_document(request: Request, filename: str = "", token: str = "", kind: str = ""):
    """A document or a pasted text, or a D&D Beyond page. token: added to that preview (several files in one
    go); kind: the area of the page the import was opened from, for entries that could be of several."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > library_file.MAX_FILE:
            raise HTTPException(413, _t("Die Datei ist zu gross (höchstens {mb} MB).", mb=library_file.MAX_FILE // (1024 * 1024)))
    before = _preview(token) if token else None

    def show() -> dict:
        doc = read_document(bytes(data), filename, kind)
        found = _sorted(doc["candidates"])
        with get_conn() as conn:
            if before is not None:
                before["candidates"] += found
                before["pairs"] += doc["pairs"]
                before["fixed"] += doc["fixed"]
                out = _preview_out(conn, token)
            else:
                label = doc["label"] or filename or ("D&D Beyond" if doc["source"] == "ddb" else _t("Eingefügter Text"))
                out = _preview_out(conn, _new_preview(doc["source"], label, found, pairs=doc["pairs"], fixed=doc["fixed"]))
        return {**out, "unreadable": doc["unreadable"]}

    return await run_in_threadpool(show)


def _document(source: str, candidates: list[dict], label: str = "", pairs=(), fixed=(), unreadable=()) -> dict:
    return {"source": source, "candidates": candidates, "label": label, "pairs": list(pairs), "fixed": list(fixed),
            "unreadable": list(unreadable)}


def read_document(data: bytes, filename: str = "", kind: str = "") -> dict:
    """What is in an uploaded file or a pasted text (filename ""), see _document."""
    ext = "." + filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext in (".odt", ".docx"):
        try:
            text = document_text.read(data, filename)
        except Exception:  # no ZIP, no document in it, broken XML
            raise HTTPException(400, _t("„{name}“ lässt sich nicht lesen. Ist das eine .docx- oder .odt-Datei?", name=filename))
    elif ext in ("", ".txt", ".md", ".json", ".html", ".htm"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
        if ext == ".json" or text.lstrip().startswith("{"):
            f = library_file.read(text)
            if not f["entries"]:
                raise HTTPException(400, _t("In der Datei steht kein lesbarer Eintrag."))
            return _document("library", [from_file(e) for e in f["entries"]], f["name"], f["pairs"], f["fixed"], f["unreadable"])
        if ext in (".html", ".htm") or _HTML.search(text):
            return _document("ddb", _ddb_candidates(text))
    else:
        raise HTTPException(400, _t("Diese Dateiart wird nicht gelesen. Möglich sind {types} und gespeicherte Seiten von D&D Beyond (.html).",
                                    types=", ".join(DOCUMENTS)))
    entries, unknown = document_import.read_text(text, kind)
    if not entries:
        raise HTTPException(400, _t("Darin wurde kein Eintrag erkannt. Unter „So muss ein Dokument aussehen“ steht für jeden Bereich ein Beispiel."))
    note = f"Importiert aus {filename}" if filename else "Importiert aus eingefügtem Text"
    return _document("file", [_candidate(k, {**body, "notes": note}, "import", filename or None, bool(body.get("is_2024")), verified=False)
                              for k, body in entries], unreadable=unknown)


@router.get("/api/library/import/example/{kind}")
def example(kind: str, lang: str = "", format: str = "text"):
    """A filled-in example of an area's document, in German or English: "text" to show it, "txt" and "docx" as a
    download."""
    if lang not in ("de", "en"):
        lang = "de" if i18n.lang() == "de" else "en"
    text = (EXAMPLES / f"{_check_kind(kind)}.{lang}.md").read_text(encoding="utf-8")
    if format not in ("docx", "txt"):
        return Response(text, media_type="text/plain; charset=utf-8")
    name = f"wyrmdesk-vorlage-{kind}.{format}" if lang == "de" else f"wyrmdesk-example-{kind}.{format}"
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    if format == "txt":
        # With a BOM and CRLF, so that every editor on Windows shows the umlauts.
        return Response(text.replace("\n", "\r\n").encode("utf-8-sig"), media_type="text/plain; charset=utf-8", headers=headers)
    return Response(document_text.write_docx(text), headers=headers,
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


def _ddb_candidates(html: str) -> list[dict]:
    if "p-article-content" in html:
        page = book_import.parse_chapter(html)
        found = [_candidate(kind, body, "ddb", page["book"]) for kind, body in book_import.library_entries(page)]
        if not found:
            raise HTTPException(400, _t("In diesem Kapitel stehen keine Werteblöcke und keine magischen Gegenstände. Ganze Kapitel liest „Einrichtung → Abenteuer von D&D Beyond“."))
        return found
    page = ddb_import.parse_page(html)
    if not page["found"]:
        raise HTTPException(400, _t("Nichts gefunden. Ist das eine Klassen-, Volks-, Hintergrund- oder Talent-Seite oder ein Buchkapitel von D&D Beyond?"))
    out = [_candidate(kind, body, ddb_import.SOURCE, e["source_name"], body["is_2024"])
           for kind, e, body in ddb_import.library_entries(page)]
    if not out:
        raise HTTPException(400, _t("{n} Einträge auf der Seite, aber keiner mit Inhalt – vermutlich nicht gekauft oder nicht angemeldet.", n=page["found"]))
    return out


@router.get("/api/library/import/preview/{token}")
def read_preview(token: str):
    """The same preview again, with what the library has by now."""
    with get_conn() as conn:
        return _preview_out(conn, token)


def _one(token: str, i: int) -> dict:
    candidates = _preview(token)["candidates"]
    if not 0 <= i < len(candidates):
        raise HTTPException(404, "not found")
    return candidates[i]


@router.get("/api/library/import/preview/{token}/{i}")
def read_candidate(token: str, i: int):
    return _one(token, i)["body"]


@router.put("/api/library/import/preview/{token}/{i}")
def change_candidate(token: str, i: int, body: dict):
    """The DM corrected an entry before importing it: that also counts as having checked it."""
    c = _one(token, i)
    try:
        new = MODELS.get(c["kind"], char_options.OptionIn).model_validate(body).model_dump()
    except ValidationError:
        raise HTTPException(422, _t("Die Angaben sind unvollständig."))
    note = c["body"].get("notes")
    c["body"] = {k: new.get(k) for k in fields(c["kind"])}
    if is_option(c["kind"]):
        c["is_2024"] = bool(new["is_2024"])
    if c["body"].get("notes") is None:
        c["body"]["notes"] = note
    c["verified"] = True
    with get_conn() as conn:
        return _row(i, c, _existing(conn, c["kind"]))


# ---------- the import ----------

def _values(c: dict) -> dict:
    """The entry's columns."""
    out = dict(c["body"])
    out["name"] = out["name"].strip()
    if is_option(c["kind"]):
        out.update(kind=c["kind"], name_en=out.get("name_en") or out["name"], is_2024=int(c["is_2024"]),
                   data=json.dumps(out.get("data") or {}))
    else:
        out["stat_block"] = json.dumps(out["stat_block"]) if out.get("stat_block") else None
        if c["kind"] == "spells":
            del out["stat_block"]
            out.update(concentration=int(bool(out["concentration"])), ritual=int(bool(out["ritual"])))
        elif c["kind"] == "items":
            out["requires_attunement"] = int(bool(out["requires_attunement"]))
        else:
            out.update(initiative_bonus=out["initiative_bonus"] or 0, verified=int(c["verified"]))
    out["source"] = c["source"]
    out.update({k: json.dumps(v) for k, v in c["extra"].items()})
    return out


def _fingerprint(row) -> str:
    """The entry as the import left it; empty columns left out, so a new one changes nothing."""
    return hashlib.sha256(json.dumps({k: row[k] for k in sorted(row.keys()) if row[k] is not None}).encode()).hexdigest()


def _merged_notes(old: str | None, note: str | None) -> str | None:
    """Replacing an entry: the new origin, then what the DM wrote. The old origin is the first line."""
    lines = (old or "").strip().split("\n")
    if lines[0].startswith(ORIGIN):
        lines = lines[1:]
    own = "\n".join(lines).strip()
    if note and own in note:  # a library file brings the same notes back
        return note
    return "\n\n".join(x for x in (note, own) if x) or None


def _copy_name(name: str, c: dict, taken) -> str:
    """A second entry of a name: "Goblin (2024)", "Goblin (Kopie)", "Goblin (Kopie 2)"."""
    marks = ["2024"] if c["is_2024"] and not is_option(c["kind"]) else []
    marks += [_t("Kopie")] + [f"{_t('Kopie')} {n}" for n in range(2, 1000)]
    return next(full for m in marks if not taken(full := f"{name} ({m})"))


def store(conn, picks: list[tuple[dict, str]]) -> dict:
    files: list[str] = []
    try:
        return _store(conn, picks, files)
    except BaseException:  # the database rolls back by itself, the pictures don't
        for f in files:
            (UPLOAD_DIR / f.rsplit("/", 1)[-1]).unlink(missing_ok=True)
        raise


def _store(conn, picks: list[tuple[dict, str]], files: list[str]) -> dict:
    """picks: (candidate, mode), the mode for a name the library has: "skip", "replace" or "copy".
    Of two picked with the same name the second becomes a copy, whatever the mode: both were wanted."""
    have: dict[str, dict] = {}
    done = {"added": [], "replaced": [], "skipped": 0}
    fresh: set[int] = set()  # ids (per table) this import wrote itself
    for c, mode in picks:
        kind, tbl = c["kind"], table(c["kind"])
        known = have.setdefault(kind, _existing(conn, kind))
        values = _values(c)
        keys = _keys(kind, values, c["is_2024"])
        old = _lookup(known, keys)
        ours = old is not None and (tbl, old["id"]) in fresh
        if old is not None and mode == "skip" and not ours:
            done["skipped"] += 1
            continue
        if kind == "races" and values.get("parent") and c["source"] == ddb_import.SOURCE:
            # A subrace names its people as the library has it (Zwerg), as the Open5e import does.
            people = known.get((values["parent"].strip().lower(), int(c["is_2024"])))
            values["parent"] = people["name"] if people else values["parent"]
        if c["image"]:  # without one, a replaced entry keeps the picture it has
            values["avatar_path"] = save_image(c["image"][1], f"x.{c['image'][0]}")
            files.append(values["avatar_path"])
        if old is not None and mode == "replace" and not ours:
            before = dict(conn.execute(f"SELECT * FROM {tbl} WHERE id = ?", (old["id"],)).fetchone())
            del values["name"]  # sheets and encounters know it by the old spelling
            values["notes"] = _merged_notes(before["notes"], values["notes"])
            if kind == "monsters":
                values.setdefault("stat_block_en", None)  # that of the old text
            conn.execute(f"UPDATE {tbl} SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?", (*values.values(), old["id"]))
            fresh.add((tbl, old["id"]))
            done["replaced"].append({"kind": kind, "id": old["id"], "before": before})
            continue
        if old is not None:
            values["name"] = _copy_name(values["name"], c, lambda n: _keys(kind, {"name": n}, c["is_2024"]) & known.keys())
            keys = _keys(kind, {"name": values["name"]}, c["is_2024"])
        new_id = conn.execute(f"INSERT INTO {tbl} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                              tuple(values.values())).lastrowid
        fresh.add((tbl, new_id))
        for key in keys:
            known.setdefault(key, {"id": new_id, "name": values["name"], "source": c["source"]})
        done["added"].append({"kind": kind, "id": new_id})
    return done


def _germanize(conn, done: dict) -> int:
    ids = [e["id"] for e in done["added"] + done["replaced"] if e["kind"] == "monsters"]
    return content_translate.germanize_monsters(conn, ids) if ids and i18n.lang() == "de" else 0


def insert_wyrmdesk(conn, kind: str, entries: list[dict], pairs, fixed) -> tuple[int, int]:
    """Everything of a kind that is not there yet, without a preview: for tools/srd_export.py, which
    builds the Charaktererstellung's content pack. Returns (added, monsters with a German stat block)."""
    translate.store_lines(conn, pairs, fixed)
    seen, picks = set(), []
    for c in _sorted([from_open5e(kind, e, _wyrmdesk_note(e)) for e in entries]):
        keys = _keys(kind, c["body"], c["is_2024"])
        if keys and not keys & seen:
            picks.append((c, "skip"))
        seen |= keys
    done = store(conn, picks)
    return len(done["added"]), _germanize(conn, done)


class PickIn(BaseModel):
    i: int
    mode: str = "skip"
    is_2024: Optional[bool] = None


class RunIn(BaseModel):
    token: str
    picks: list[PickIn]


@router.post("/api/library/import/run")
def run_import(body: RunIn):
    p = _preview(body.token)
    picks = []
    for pick in body.picks:
        c = _one(body.token, pick.i)
        if pick.mode not in ("skip", "replace", "copy"):
            raise HTTPException(400, "unknown mode")
        if pick.is_2024 is not None and is_option(c["kind"]):
            c["is_2024"] = c["body"]["is_2024"] = pick.is_2024
        missing, blocked = _missing(c["kind"], c["body"])
        if blocked:
            raise HTTPException(400, _t("„{name}“: Es fehlt noch {what}.", name=c["body"].get("name") or "?", what=", ".join(missing)))
        picks.append((c, pick.mode))
    if not picks:
        raise HTTPException(400, _t("Nichts ausgewählt."))
    with get_conn() as conn:
        # The German lines of the Wyrmdesk-Inhalte: spells, items and options show German texts right
        # away, monsters get their German stat block. An undo leaves them, they change no entry.
        translate.store_lines(conn, p["pairs"], p["fixed"])
        done = store(conn, picks)
        if p["source"] == "wyrmdesk":
            _germanize(conn, done)
        for e in done["added"] + done["replaced"]:
            e["after"] = _fingerprint(conn.execute(f"SELECT * FROM {table(e['kind'])} WHERE id = ?", (e["id"],)).fetchone())
        import_id = None
        if done["added"] or done["replaced"]:
            import_id = conn.execute(
                "INSERT INTO library_imports (source, label, added, replaced, data) VALUES (?, ?, ?, ?, ?)",
                (p["source"], p["label"], len(done["added"]), len(done["replaced"]),
                 json.dumps({"added": done["added"], "replaced": done["replaced"]}))).lastrowid
            conn.execute("DELETE FROM library_imports WHERE id NOT IN (SELECT id FROM library_imports ORDER BY id DESC LIMIT ?)",
                         (KEEP_IMPORTS,))
    return {"id": import_id, "added": len(done["added"]), "replaced": len(done["replaced"]), "skipped": done["skipped"]}


# ---------- taking an import back ----------

@router.get("/api/library/imports")
def list_imports(limit: int = 5):
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, source, label, added, replaced, created_at FROM library_imports ORDER BY id DESC LIMIT ?", (limit,))]


@router.post("/api/library/imports/{import_id}/undo")
def undo_import(import_id: int):
    """Added entries go, replaced ones come back as they were. What was changed since (edited, a new
    picture, a later import) stays as it is now."""
    removed = restored = 0
    kept = []
    with get_conn() as conn:
        row = conn.execute("SELECT data FROM library_imports WHERE id = ?", (import_id,)).fetchone()
        if row is None:
            raise HTTPException(404, _t("Dieser Import ist schon rückgängig gemacht oder zu alt."))
        data = json.loads(row["data"])
        for e in data["replaced"] + data["added"]:
            tbl = table(e["kind"])
            now = conn.execute(f"SELECT * FROM {tbl} WHERE id = ?", (e["id"],)).fetchone()
            if now is None:
                continue  # deleted since
            if _fingerprint(now) != e["after"]:
                kept.append(now["name"])
            elif "before" in e:
                old = {k: v for k, v in e["before"].items() if k in now.keys() and k != "id"}
                conn.execute(f"UPDATE {tbl} SET {', '.join(f'{k} = ?' for k in old)} WHERE id = ?", (*old.values(), e["id"]))
                restored += 1
            else:
                conn.execute(f"DELETE FROM {tbl} WHERE id = ?", (e["id"],))
                removed += 1
        conn.execute("DELETE FROM library_imports WHERE id = ?", (import_id,))
    return {"removed": removed, "restored": restored, "kept": kept}
