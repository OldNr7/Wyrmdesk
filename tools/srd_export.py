"""Exports the SRD (5.1 and 5.2) as the "Wyrmdesk-Inhalte" for the website, with German texts.

    python tools/srd_export.py --out ../wyrmdesk-webseite/inhalte/srd             # export
    python tools/srd_export.py --out … --dry-run                                  # only count
    python tools/srd_export.py --out … --reuse                                    # Open5e parts from --out
    python tools/srd_export.py --out … --memory ~/.local/share/Wyrmdesk/dmtool.db  # reuse translations
    DEEPL_API_KEY=… python tools/srd_export.py --out … --max-chars 400000          # translate the rest

Run it with the Kampagnenbuch's Python environment (e.g. dmtool/desktop/.venv): it uses the app's own
Open5e import (open5e.py, char_options.py), so the entries are exactly what the "SRD only" bulk import
fetches, in the same normalized form the library inserts (library.py, wyrmdesk_content.py).

German: every text the Kampagnenbuch would translate is split into lines like translate.py does. A
line's German comes from, in this order, the export's own translation file (uebersetzungen-de.json in
--out, from earlier runs), a Kampagnenbuch database given with --memory (read only; only lines that
occur in the SRD are taken, nothing else of it leaves), and DeepL for the rest (up to --max-chars per
run, so the free plan's 500 000 characters a month are not overrun; run again next month).
The translation file is written after every DeepL batch, so a stop (quota) loses nothing.

The mundane gear (adventuring gear, packs with their contents, tools, mounts and vehicles, with weight
and cost) comes from 5e-bits (dnd5eapi.co, SRD 5.1 and 5.2), as Open5e only has the weapons and armor
of it. It goes into equipment.json beside those, so every Kampagnenbuch version imports it as items.
Its German names are written by hand (srd_gear_de.py), its cost and contents lines are put into German
here; the descriptions are translated like everything else.

Also written: charaktererstellung.json, the content pack for the Charaktererstellung's open mode (classes,
peoples, backgrounds, feats, items and spells with their German texts, in the shape the Kampagnenbuch's
"Charakterinhalte exportieren" gives). It is made by importing the entries into a fresh, temporary
Kampagnenbuch database with the app's own code (library_import.insert_wyrmdesk, main.content_pack), so the
public Charaktererstellung only ever holds the SRD, never anything else of a library.

Nothing is written to any Kampagnenbuch database of yours.
"""
import argparse
import asyncio
import datetime
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dmtool" / "backend"))
# The temporary database the content pack is built in (deleted and made anew every run).
os.environ["DB_PATH"] = str(Path(os.environ.get("TMPDIR", "/tmp")) / "srd-export" / "dmtool.db")

import httpx  # noqa: E402

from app import char_options, content_translate, i18n, open5e, translate  # noqa: E402

sys.path.insert(0, str(ROOT / "tools"))
from srd_gear_de import GEAR_DE  # noqa: E402

FORMAT = 1
OPTION_KINDS = ("classes", "subclasses", "races", "backgrounds", "feats")
TRANSLATIONS_FILE = "uebersetzungen-de.json"
CONTENT_PACK_FILE = "charaktererstellung.json"
ATTRIBUTION = {
    "de": "Enthält Material aus dem System Reference Document 5.1 und 5.2 von Wizards of the Coast LLC, "
          "lizenziert unter CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Abgerufen über Open5e und 5e-bits. "
          "Deutsche Texte: eigene Übersetzung (maschinell mit DeepL, teils von Hand).",
    "en": "Includes material from the System Reference Document 5.1 and 5.2 by Wizards of the Coast LLC, "
          "licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Retrieved via Open5e and 5e-bits. "
          "German texts: own translation (machine translated with DeepL, partly by hand).",
}


# ---------- entries ----------

BITS_BASE = "https://www.dnd5eapi.co"
GEAR_NOTE = "Importiert von 5e-bits (SRD-Ausrüstung)"
COIN_DE = {"cp": ("Kupferstück", "Kupferstücke"), "sp": ("Silberstück", "Silberstücke"),
           "ep": ("Elektrumstück", "Elektrumstücke"), "gp": ("Goldstück", "Goldstücke"), "pp": ("Platinstück", "Platinstücke")}


async def _bits(client: httpx.AsyncClient, path: str):
    for attempt in range(4):
        try:
            resp = await client.get(BITS_BASE + path)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError:
            if attempt == 3:
                raise
            await asyncio.sleep(2 * (attempt + 1))


async def _bits_all(client: httpx.AsyncClient, ruleset: str) -> list[dict]:
    index = (await _bits(client, f"/api/{ruleset}/equipment"))["results"]
    sem = asyncio.Semaphore(8)

    async def one(r):
        async with sem:
            return await _bits(client, r["url"])
    return list(await asyncio.gather(*(one(r) for r in index)))


def _cats(e: dict) -> set[str]:
    out = {c["index"] for c in e.get("equipment_categories") or []}
    for key in ("equipment_category", "gear_category"):
        if e.get(key):
            out.add(e[key]["index"])
    return out


def _cost(c: dict | None) -> str | None:
    return f"{c['quantity']} {c['unit']}" if c and c.get("quantity") is not None else None


def _gear_type(e: dict) -> str:
    cats = _cats(e)
    for cat, label in (("equipment-packs", "Equipment Pack"), ("ammunition", "Ammunition"), ("arcane-foci", "Arcane Focus"),
                       ("druidic-foci", "Druidic Focus"), ("holy-symbols", "Holy Symbol"), ("kits", "Kit"),
                       ("artisans-tools", "Tools (Artisan's Tools)"), ("musical-instruments", "Tools (Musical Instrument)"),
                       ("gaming-sets", "Tools (Gaming Set)"), ("other-tools", "Tools")):
        if cat in cats:
            return label
    if e.get("tool_category"):
        return "Tools" if e["tool_category"] == "Other Tools" else f"Tools ({e['tool_category']})"
    if e.get("vehicle_category"):
        return "Mount" if "Mounts" in e["vehicle_category"] else f"Vehicle ({e['vehicle_category']})"
    return "Tools" if "tools" in cats else "Adventuring Gear"


def _contents(e: dict) -> list[dict]:
    return [{"name": c["item"]["name"], "qty": c.get("quantity") or 1} for c in e.get("contents") or []]


async def fetch_gear() -> list[dict]:
    """The SRD's mundane gear from 5e-bits: all of SRD 5.1 that is no weapon or armor, and of SRD 5.2
    what has a name 5.1 doesn't have ("Rope" beside "Rope, hempen (50 feet)"); a pack of 5.1 also
    carries its contents by the 5.2 rules. Weight in pounds per piece (ammunition: per piece of the
    bundle the SRD prices), a pack's from its contents."""
    async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers={"User-Agent": "Wyrmdesk-SRD-Export"}) as client:
        old, new = await asyncio.gather(_bits_all(client, "2014"), _bits_all(client, "2024"))
    skip = {"weapon", "weapons", "armor"}
    old = [e for e in old if not _cats(e) & skip]
    new = [e for e in new if not _cats(e) & skip]
    known = {e["name"].lower() for e in old}
    new_by_name = {e["name"].lower(): e for e in new}
    picked = [(e, "2014") for e in old] + [(e, "2024") for e in new if e["name"].lower() not in known]
    weight = {e["name"].lower(): e["weight"] / (e.get("quantity") or 1) for e, _ in picked if e.get("weight") is not None}
    out = []
    for e, ruleset in picked:
        name = e["name"]
        sb: dict = {"ruleset": ruleset}
        if GEAR_DE.get(name.lower()):
            sb["name_de"] = GEAR_DE[name.lower()]
        if _cost(e.get("cost")):
            sb["cost"] = _cost(e["cost"])
        if (e.get("quantity") or 1) > 1:
            sb["bundle"] = e["quantity"]
        contents = _contents(e)
        if contents:
            sb["contents"] = contents
            later = new_by_name.get(name.lower())
            if ruleset == "2014" and later and _contents(later):
                sb["contents_2024"] = _contents(later)
        if e.get("weight") is not None:
            sb["weight"] = round(e["weight"] / (e.get("quantity") or 1), 3)
        elif contents and all(c["name"].lower() in weight for c in contents):
            sb["weight"] = round(sum(weight[c["name"].lower()] * c["qty"] for c in contents), 3)
        if e.get("speed"):
            sb["speed"] = f"{e['speed']['quantity']} {e['speed']['unit']}"
        if e.get("capacity"):
            sb["capacity"] = e["capacity"]
        text = [p.strip() for p in (e.get("desc") or e.get("description") or []) if p and p.strip()]
        out.append({"name": name, "item_type": _gear_type(e), "desc": "\n\n".join(text + _facts(sb)),
                    "stat_block": sb, "notes": GEAR_NOTE})
    missing = sorted({e["name"] for e in out if not e["stat_block"].get("name_de")}
                     | {c["name"] for e in out for c in e["stat_block"].get("contents", []) + e["stat_block"].get("contents_2024", [])
                        if not GEAR_DE.get(c["name"].lower())})
    if missing:
        print(f"  ohne deutschen Namen (srd_gear_de.py): {', '.join(missing)}")
    return sorted(out, key=lambda i: i["name"].lower())


def _facts(sb: dict) -> list[str]:
    """The lines on cost and contents at the end of a gear item's description (English)."""
    out = []
    if sb.get("cost"):
        out.append(f"**Cost:** {sb['cost']}" + (f" (for {sb['bundle']})" if sb.get("bundle") else ""))
    if sb.get("contents"):
        out.append("**Contents:** " + ", ".join(f"{c['qty']} {c['name']}" for c in sb["contents"]))
    return out


def _coins_de(cost: str) -> str:
    n, unit = cost.split(" ", 1)
    one, many = COIN_DE.get(unit, (unit, unit))
    return f"{n} {one if n == '1' else many}"


def gear_lines(gear: list[dict]) -> dict[str, str]:
    """German for the lines _facts adds: made here, not translated."""
    out = {}
    for e in gear:
        sb = e["stat_block"]
        en = _facts(sb)
        if sb.get("cost"):
            out[en.pop(0)] = f"**Kosten:** {_coins_de(sb['cost'])}" + (f" (für {sb['bundle']})" if sb.get("bundle") else "")
        if sb.get("contents"):
            out[en.pop(0)] = "**Inhalt:** " + ", ".join(f"{c['qty']} {GEAR_DE.get(c['name'].lower(), c['name'])}" for c in sb["contents"])
    return out


def reuse_entries(out: Path) -> dict[str, list[dict]]:
    """The Open5e parts of an earlier export in --out (its equipment without the gear of 5e-bits)."""
    entries = {kind: json.loads((out / f"{kind}.json").read_text(encoding="utf-8"))
               for kind in ("monsters", "spells", "items", "equipment", *OPTION_KINDS)}
    entries["equipment"] = [e for e in entries["equipment"] if e.get("notes") != GEAR_NOTE]
    return entries


async def fetch_entries() -> dict[str, list[dict]]:
    """English entries (UI language en: SRD options keep their English names; the Kampagnenbuch gives
    them German ones on import, like its own Open5e import does)."""
    i18n._current.set("en")
    out: dict[str, list[dict]] = {}
    for kind in ("monsters", "spells", "items"):
        print(f"  {kind} …", flush=True)
        out[kind] = await open5e.fetch_all(kind, srd_only=True)
    print("  equipment …", flush=True)
    out["equipment"] = await open5e.get_srd_equipment()
    for kind in OPTION_KINDS:
        print(f"  {kind} …", flush=True)
        out[kind] = await char_options.fetch_kind(kind, srd_only=True)
    for entries in out.values():
        entries.sort(key=lambda e: ((e.get("name") or "").lower(), e.get("slug") or ""))
    return out


def texts_of(kind: str, entry: dict) -> list[str]:
    """The texts the Kampagnenbuch translates for an entry of this kind (translate.py,
    content_translate.py)."""
    if kind == "monsters":
        return content_translate._monster_texts(entry.get("stat_block") or {})
    if kind == "spells":
        return translate._spell_texts(entry)
    if kind in ("items", "equipment"):
        return translate._item_texts(entry)
    return translate._option_texts(entry)


def lines_needed(entries: dict[str, list[dict]]) -> list[str]:
    seen: dict[str, None] = {}
    for kind, items in entries.items():
        for e in items:
            for text in texts_of(kind, e):
                for piece in translate.split_text(text)[1]:
                    seen.setdefault(piece)
    return list(seen)


# ---------- translations ----------

def load_own(out: Path) -> dict[str, str]:
    path = out / TRANSLATIONS_FILE
    if not path.exists():
        return {}
    return {en: de for en, de in json.loads(path.read_text(encoding="utf-8"))["lines"]}


def load_memory(db: Path, wanted: set[str]) -> dict[str, str]:
    """Lines of the SRD already translated in a Kampagnenbuch database (opened read only)."""
    by_hash = {translate._hash(s): s for s in wanted}
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT source_hash, text_de FROM translations WHERE manual = 0").fetchall()
    finally:
        conn.close()
    return {by_hash[h]: de for h, de in rows if h in by_hash}


def save_translations(out: Path, lines: dict[str, str], needed: list[str]) -> None:
    pairs = [[en, lines[en]] for en in needed if en in lines]
    # Fixed terms that occur in the SRD, also as corrections: they replace older translations
    # in a Kampagnenbuch's memory too (translate.store_lines).
    fixed = [[en, de] for en, de in translate.FIXED_TERMS.items() if en in set(needed)]
    data = {"format": FORMAT, "lang": "de", "lines": pairs, "fixed": fixed}
    (out / TRANSLATIONS_FILE).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


async def deepl(todo: list[str], lines: dict[str, str], out: Path, needed: list[str]) -> tuple[int, bool]:
    """Translates the lines with the Kampagnenbuch's DeepL code (glossary, markup), saving after each
    batch. Returns (characters translated, quota used up)."""
    key = (os.environ.get("DEEPL_API_KEY") or "").strip()
    if not key:
        print("  DEEPL_API_KEY fehlt: keine Übersetzung.")
        return 0, False
    i18n._current.set("de")  # translate._api_key() only answers for a German UI
    done_chars = 0
    async with httpx.AsyncClient(timeout=60) as client:
        glossary = await _glossary(client)
        batches, batch, size = [], [], 0
        for p in todo:
            if batch and (len(batch) >= translate.BATCH_TEXTS or size + len(p) > translate.BATCH_CHARS):
                batches.append(batch)
                batch, size = [], 0
            batch.append(p)
            size += len(p)
        if batch:
            batches.append(batch)
        try:
            for n, b in enumerate(batches, 1):
                done, refused = await translate._translate_lines(client, b, glossary)
                for en, de in done:
                    lines[en] = de
                done_chars += sum(len(en) for en, _ in done)
                if refused:
                    print(f"  {len(refused)} Zeilen von DeepL abgelehnt (bleiben englisch).")
                save_translations(out, lines, needed)
                print(f"  DeepL: Paket {n}/{len(batches)}, {done_chars} Zeichen", flush=True)
        except translate.QuotaExceeded:
            return done_chars, True
        finally:
            if glossary:
                try:
                    await client.delete(f"{translate._api_url()}/v2/glossaries/{glossary}", headers=translate._headers())
                except httpx.HTTPError:
                    pass
    return done_chars, False


async def _glossary(client: httpx.AsyncClient) -> str | None:
    """A glossary for this run only (deleted afterwards), with the Kampagnenbuch's rule terms."""
    try:
        resp = await client.post(
            f"{translate._api_url()}/v2/glossaries", headers=translate._headers(),
            json={"name": "Wyrmdesk SRD-Export", "source_lang": "en", "target_lang": "de",
                  "entries": translate._glossary_tsv(), "entries_format": "tsv"})
        translate._raise_for(resp)
        return resp.json().get("glossary_id")
    except Exception as e:  # without a glossary DeepL still translates
        print(f"  Glossar nicht angelegt ({e}), übersetze ohne.")
        return None


# ---------- output ----------

def coverage(entries: dict[str, list[dict]], lines: dict[str, str]) -> dict[str, dict]:
    """Per kind: entries, and how many of them are completely available in German."""
    out = {}
    for kind, items in entries.items():
        full = sum(1 for e in items
                   if all(p in lines for t in texts_of(kind, e) for p in translate.split_text(t)[1]))
        out[kind] = {"entries": len(items), "german": full}
    return out


def content_pack(entries: dict[str, list[dict]], lines: dict[str, str], needed: list[str]) -> dict:
    """The Charaktererstellung's content pack, built in a fresh temporary Kampagnenbuch database."""
    from app import db, library_import, main as dm_main  # main: only here, it sets up the whole app

    path = Path(os.environ["DB_PATH"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    db.init_db()
    i18n._current.set("de")  # German names of the SRD options, as a German Kampagnenbuch imports them
    pairs = [(en, lines[en]) for en in needed if en in lines]
    fixed = [(en, de) for en, de in translate.FIXED_TERMS.items() if en in set(needed)]
    with db.get_conn() as conn:
        library_import.insert_wyrmdesk(conn, "spells", entries["spells"], pairs, fixed)
        library_import.insert_wyrmdesk(conn, "items", entries["items"] + [{**e, "equipment": True} for e in entries["equipment"]],
                                (), ())
        for kind in OPTION_KINDS:
            names = char_options.NAMES_DE[kind]
            library_import.insert_wyrmdesk(conn, kind, [{**e, "name": names.get(e["name_en"], e["name_en"])} for e in entries[kind]],
                                    (), ())
        pack = dm_main.content_pack(conn)
    path.unlink(missing_ok=True)
    return pack


def write(out: Path, entries: dict[str, list[dict]], lines: dict[str, str], needed: list[str]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for kind, items in entries.items():
        (out / f"{kind}.json").write_text(json.dumps(items, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    save_translations(out, lines, needed)
    pack = content_pack(entries, lines, needed)
    (out / CONTENT_PACK_FILE).write_text(json.dumps(pack, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    cov = coverage(entries, lines)
    index = {
        "format": FORMAT,
        "name": "SRD 5.1 + 5.2",
        "generated": datetime.date.today().isoformat(),
        "license": "CC BY 4.0",
        "attribution": ATTRIBUTION,
        "files": {**{kind: f"{kind}.json" for kind in entries}, "translations_de": TRANSLATIONS_FILE,
                  "content_pack": CONTENT_PACK_FILE},
        "counts": cov,
        "lines": {"total": len(needed), "german": sum(1 for p in needed if p in lines)},
    }
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True, type=Path, help="Zielordner (z. B. ../wyrmdesk-webseite/inhalte/srd)")
    ap.add_argument("--memory", type=Path, help="Datenbank eines Kampagnenbuchs mit Übersetzungen (nur lesend)")
    ap.add_argument("--max-chars", type=int, default=0, help="höchstens so viele Zeichen über DeepL (0 = keine)")
    ap.add_argument("--dry-run", action="store_true", help="nur zählen, nichts schreiben")
    ap.add_argument("--reuse", action="store_true", help="Einträge von Open5e aus --out nehmen, nur die Ausrüstung neu holen")
    args = ap.parse_args()

    if args.reuse:
        print(f"Nehme die Open5e-Einträge aus {args.out} …")
        entries = reuse_entries(args.out)
    else:
        print("Hole Einträge von Open5e (SRD 5.1 + 5.2) …")
        entries = await fetch_entries()
    print("Hole die Ausrüstung von 5e-bits (SRD 5.1 + 5.2) …")
    taken = {(e.get("name") or "").lower() for e in entries["equipment"]}
    gear = [g for g in await fetch_gear() if g["name"].lower() not in taken]  # "Net": a weapon of Open5e already
    entries["equipment"] = sorted(entries["equipment"] + gear, key=lambda e: ((e.get("name") or "").lower(), e.get("slug") or ""))
    needed = lines_needed(entries)
    lines = load_own(args.out)
    own = len(lines)
    lines.update(gear_lines(gear))
    if args.memory:
        for en, de in load_memory(args.memory, set(needed) - set(lines)).items():
            lines.setdefault(en, de)
    lines.update({en: de for en, de in translate.FIXED_TERMS.items() if en in set(needed)})
    missing = [p for p in needed if p not in lines]
    print(f"Einträge: " + ", ".join(f"{k} {len(v)}" for k, v in entries.items()))
    print(f"Zeilen: {len(needed)}, davon übersetzt {len(needed) - len(missing)} "
          f"({own} aus früheren Läufen, {len(lines) - own} aus --memory), "
          f"fehlen {len(missing)} mit {sum(len(p) for p in missing)} Zeichen")
    if args.dry_run:
        return

    if args.max_chars and missing:
        todo, used = [], 0
        for p in missing:
            if used + len(p) > args.max_chars:
                break
            todo.append(p)
            used += len(p)
        args.out.mkdir(parents=True, exist_ok=True)
        chars, quota = await deepl(todo, lines, args.out, needed)
        print(f"DeepL: {chars} Zeichen übersetzt" + (" – Monatskontingent erschöpft" if quota else ""))

    write(args.out, entries, lines, needed)
    left = [p for p in needed if p not in lines]
    print(f"Geschrieben nach {args.out}. Noch ohne Deutsch: {len(left)} Zeilen, {sum(len(p) for p in left)} Zeichen.")


if __name__ == "__main__":
    asyncio.run(main())
