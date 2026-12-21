"""Vereinheitlichte, rein lesende Regelwerk-Suche über Bestiarium, Items, Zauber und die vier
char_options-Arten (Klassen/Unterklassen/Völker/Hintergründe/Talente) hinweg. Für den
Schnellzugriff in der Battlemap gedacht – nicht für public.py (Beamer/Spieler), da Monsterstats
und GM-Notizen hier nicht hingehören.
"""
import json

from fastapi import APIRouter, HTTPException

from . import char_options, library, translate
from .db import get_conn, row_to_dict

router = APIRouter()

KINDS = ("monster", "item", "spell", *char_options.KINDS)


@router.get("/api/lookup")
def lookup_index():
    with get_conn() as conn:
        rows = [{"kind": "monster", "id": r["id"], "name": r["name"]}
                for r in conn.execute("SELECT id, name FROM custom_monsters")]
        rows += [{"kind": "item", "id": r["id"], "name": r["name"]}
                 for r in conn.execute("SELECT id, name FROM custom_items")]
        rows += [{"kind": "spell", "id": r["id"], "name": r["name"]}
                 for r in conn.execute("SELECT id, name FROM custom_spells")]
        # Deutsche Namen der Fähigkeiten aus dem Übersetzungsspeicher (translate.py), damit man sie auch
        # auf Deutsch findet; "feature" bleibt der englische Name, mit dem das Detail sie heraussucht.
        mem = translate.Memory(conn)
        for o in char_options.list_options(conn, lean=True):
            rows.append({"kind": o["kind"], "id": o["id"], "name": o["name"]})
            # Einzelne Fähigkeiten (Extra Attack, Land's Stride, …) auch über ihren eigenen Namen
            # auffindbar machen; der Treffer öffnet die ganze Klasse/Unterklasse/… mit dem Text.
            features = o["data"].get("features") or o["data"].get("traits") or o["data"].get("benefits") or []
            for f in features:
                if f.get("name"):
                    # "feature" lässt den Detail-Aufruf gezielt nur diese eine Fähigkeit holen,
                    # statt der ganzen Klasse/Unterklasse/… (sonst wird der Beamer zu voll).
                    row = {"kind": o["kind"], "id": o["id"], "name": f"{f['name']} ({o['name']})",
                           "feature": f["name"]}
                    name_de = mem.text(f["name"])
                    if name_de and name_de.strip() != f["name"].strip():
                        row["name_de"] = f"{name_de} ({o['name']})"
                    rows.append(row)
    return rows


@router.get("/api/lookup/{kind}/{item_id}")
def lookup_detail(kind: str, item_id: int, feature: str | None = None):
    if kind not in KINDS:
        raise HTTPException(404, "unknown kind")
    with get_conn() as conn:
        if kind == "monster":
            return library._get_monster(conn, item_id)
        if kind == "item":
            return translate.attach_item(library._get_item(conn, item_id), translate.Memory(conn))
        if kind == "spell":
            row = conn.execute("SELECT * FROM custom_spells WHERE id = ?", (item_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "spell not found")
            return translate.attach_spell(row_to_dict(row), translate.Memory(conn))
        option = translate.attach_option(char_options.get_option(conn, item_id), translate.Memory(conn))
        if feature is None:
            return option
        items = option["data"].get("features") or option["data"].get("traits") or option["data"].get("benefits") or []
        match = next((f for f in items if f.get("name") == feature), None)
        if match is None:
            raise HTTPException(404, "feature not found")
        # Eine einzelne Fähigkeit, verpackt wie eine winzige "Option" ohne eigene Kernfakten/Liste –
        # optionDetailHtml() rendert sie dadurch unverändert, nur eben allein statt der ganzen Karte.
        card = {"name": f"{match['name']} ({option['name']})", "desc": match.get("desc"), "data": {}}
        if match.get("name_de"):
            card["name_de"] = f"{match['name_de']} ({option['name']})"
        if match.get("desc_de"):
            card["desc_de"] = match["desc_de"]
        return card


# ---------- Story: NPCs, Orte, Kapitel und Fraktionen der gewählten Kampagne ----------
# Nur für den Spielleiter (inklusive Geheimnissen); es gibt bewusst keinen Weg auf den Beamer.

STORY_TYPES = ("npc", "place", "location", "faction")


def _story_row(conn, campaign_id, entry_id: int):
    row = conn.execute(
        f"SELECT * FROM entries WHERE id = ? AND campaign_id = ? AND type IN ({','.join('?' * len(STORY_TYPES))})",
        (entry_id, campaign_id, *STORY_TYPES),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "entry not found")
    return row


def _story_brief(row) -> dict:
    fields = json.loads(row["fields"] or "{}")
    return {"id": row["id"], "type": row["type"], "name": row["name"], "kind": fields.get("kind") or ""}


def story_index(campaign_id) -> list[dict]:
    """Every story entry of the campaign, lean: [{id, type, name, kind}] (kind: Art eines Orts/Kapitels)."""
    if campaign_id is None:
        return []
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT id, type, name, fields FROM entries WHERE campaign_id = ? "
            f"AND type IN ({','.join('?' * len(STORY_TYPES))}) ORDER BY name COLLATE NOCASE",
            (campaign_id, *STORY_TYPES),
        ).fetchall()
        return [_story_brief(r) for r in rows]


def story_detail(campaign_id, entry_id: int) -> dict:
    """One story entry in full, with where it lies (parent) and what lies or lives in it (children)."""
    with get_conn() as conn:
        entry = row_to_dict(_story_row(conn, campaign_id, entry_id))
        entry["fields"] = json.loads(entry["fields"] or "{}")
        entry["known"] = bool(entry["known"])
        parent = None
        if entry["parent_id"]:
            row = conn.execute("SELECT id, type, name, fields FROM entries WHERE id = ?", (entry["parent_id"],)).fetchone()
            if row is not None:
                parent = _story_brief(row)
        entry["parent"] = parent
        entry["children"] = [_story_brief(r) for r in conn.execute(
            f"SELECT id, type, name, fields FROM entries WHERE parent_id = ? "
            f"AND type IN ({','.join('?' * len(STORY_TYPES))}) ORDER BY type, name COLLATE NOCASE",
            (entry_id, *STORY_TYPES),
        )]
        return entry
