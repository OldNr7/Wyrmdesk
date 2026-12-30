import asyncio
import base64
import io
import json
import math
import zipfile
from typing import Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .. import internal
from . import audio, kb, links, live, monster_spells, spells, tracker, vision
from .common import APP_DIR, setup_common
from .db import (
    AUDIO_DIR, BEAMER_IMG_DIR, IMAGE_EXTS, MAP_DIR, TOKEN_DIR, current_campaign, get_conn, get_settings, row_to_dict,
    set_setting,
)
from ..i18n import t as _t

app = FastAPI(title="Wyrmdesk – Battlemap")


# ---------- schemas ----------

class SceneIn(BaseModel):
    name: str


class CampaignChoice(BaseModel):
    campaign_id: int


class ScenePatch(BaseModel):
    name: Optional[str] = None
    campaign_id: Optional[int] = None  # assign a scene (one without a campaign) to one
    grid_size: Optional[float] = None
    grid_ox: Optional[float] = None
    grid_oy: Optional[float] = None
    show_grid: Optional[bool] = None
    fog_enabled: Optional[bool] = None
    view_x: Optional[float] = None
    view_y: Optional[float] = None
    view_zoom: Optional[float] = None
    vision_enabled: Optional[bool] = None
    grid_locked: Optional[bool] = None
    compass: Optional[bool] = None
    north: Optional[int] = None


GRID_FIELDS = {"grid_size", "grid_ox", "grid_oy"}


class WallIn(BaseModel):
    a: list[float]
    b: list[float]
    kind: str = "wall"  # wall | door


class WallsIn(BaseModel):
    segments: list[WallIn]


class FogOp(BaseModel):
    mode: str  # reveal | hide
    shape: str  # rect | poly | brush | all
    points: list[list[float]] = []
    radius: float = 0


class AreaIn(BaseModel):
    name: str
    points: list[list[float]]


class AreaPatch(BaseModel):
    # The sound when the area is revealed (audio_files.id), null: none.
    sound: Optional[int] = None


TEMPLATE_SHAPES = {"cone", "circle", "square", "line"}


class TemplateIn(BaseModel):
    shape: str  # cone (quarter circle) | circle | square | line
    x: float
    y: float
    size: float = 20  # feet: cone and line length, circle radius, square side
    width: float = 5  # feet, lines only
    angle: float = 0  # radians; cones and lines turn around (x, y)
    on_player: bool = True
    label: Optional[str] = None  # spell name, shown to the DM only


class NoteIn(BaseModel):
    x: float
    y: float
    text: str = ""
    open: bool = True
    # An encounter marker: a click on it shows this encounter in the tracker.
    encounter_id: Optional[int] = None
    encounter: Optional[str] = None


class NotePatch(BaseModel):
    x: Optional[float] = None
    y: Optional[float] = None
    text: Optional[str] = None
    open: Optional[bool] = None


class TemplatePatch(BaseModel):
    x: Optional[float] = None
    y: Optional[float] = None
    size: Optional[float] = None
    width: Optional[float] = None
    angle: Optional[float] = None
    on_player: Optional[bool] = None


class TokenIn(BaseModel):
    name: str
    x: float
    y: float
    size: float = 1
    color: str = "#c0392b"
    image: Optional[str] = None
    combatant_id: Optional[int] = None
    on_player: bool = True


class TokenPatch(BaseModel):
    name: Optional[str] = None
    x: Optional[float] = None
    y: Optional[float] = None
    size: Optional[float] = None
    color: Optional[str] = None
    image: Optional[str] = None
    combatant_id: Optional[int] = None
    on_player: Optional[bool] = None
    vision: Optional[bool] = None  # player tokens only (linked to a combatant of kind pc)
    darkvision: Optional[int] = None  # feet; null: as the character sheet says


class LookupRef(BaseModel):
    kind: str
    id: int
    feature: Optional[str] = None


class SettingsPatch(BaseModel):
    active_scene_id: Optional[int] = None
    active_beamer_image_id: Optional[int] = None
    blackout: Optional[bool] = None
    calibrate: Optional[bool] = None
    ppi: Optional[float] = None
    rotation: Optional[int] = None
    fog_color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    keystone: Optional[list[list[float]]] = None
    reset_keystone: bool = False
    tracker_strip: Optional[bool] = None
    tracker_strip_px: Optional[int] = None
    handout_overlay: Optional[bool] = None
    title_screen: Optional[bool] = None
    compass_corner: Optional[str] = Field(None, pattern=r"^(tl|tr|bl|br)$")
    lookup: Optional[LookupRef] = None
    lookup_scale: Optional[float] = Field(None, ge=0.4, le=3.0)


class LightingPatch(BaseModel):
    darkness: Optional[float] = None
    indoorDarkness: Optional[float] = None


class WeatherPatch(BaseModel):
    fog: Optional[float] = None
    fogColor: Optional[str] = None
    rain: Optional[float] = None
    snow: Optional[float] = None
    windFrom: Optional[float] = None
    wind: Optional[float] = None


class BeamerImagePatch(BaseModel):
    name: str


AUDIO_KIND = r"^(music|ambience|effect)$"


class AudioPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1)
    kind: Optional[str] = Field(None, pattern=AUDIO_KIND)
    volume: Optional[float] = Field(None, ge=0, le=1)
    loop: Optional[bool] = None


class AudioLevels(BaseModel):
    music: Optional[float] = Field(None, ge=0, le=1)
    ambience: Optional[float] = Field(None, ge=0, le=1)
    effect: Optional[float] = Field(None, ge=0, le=1)


class SceneAudio(BaseModel):
    # Left out: stays; null: none.
    music: Optional[int] = None
    ambience: Optional[list[int]] = None
    auto: Optional[bool] = None


class AudioWeather(BaseModel):
    # Left out: stays; null: none.
    rain: Optional[int] = None
    wind: Optional[int] = None
    thunder: Optional[int] = None


# ---------- helpers ----------

def _scene_or_404(conn, scene_id: int) -> dict:
    scene = live.scene_detail(conn, scene_id)
    if scene is None:
        raise HTTPException(404, "scene not found")
    return scene


def _save_fog(conn, scene_id: int, ops: list) -> None:
    conn.execute("UPDATE scenes SET fog_ops = ? WHERE id = ?", (json.dumps(ops), scene_id))


def _drop_fog_base(conn, scene: dict) -> None:
    """Forget the flattened fog image, e.g. once a fill of the whole map covers it."""
    if scene["fog_base"]:
        conn.execute("UPDATE scenes SET fog_base = NULL WHERE id = ?", (scene["id"],))
        (MAP_DIR / scene["fog_base"]).unlink(missing_ok=True)


def _image_ext(filename: str) -> str:
    ext = (filename or "").rsplit(".", 1)[-1].lower()
    if ext not in IMAGE_EXTS:
        raise HTTPException(400, f"unsupported image type: {ext}")
    return ext


def _save_walls(conn, scene_id: int, walls: list) -> None:
    conn.execute("UPDATE scenes SET walls = ? WHERE id = ?", (json.dumps(walls), scene_id))


async def update_vision(scene_id: int, force: bool = False) -> None:
    """Recompute line of sight for the scene's vision tokens and reveal what they see.

    Newly seen ground is appended to the fog as a reveal op, so explored areas stay
    open after the viewpoint moves on. `force` re-reveals the current view even if it
    didn't change (after the fog was reset).
    """
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM scenes WHERE id = ?", (scene_id,)).fetchone()
        if row is None:
            return
        viewers = conn.execute(
            "SELECT id, x, y FROM tokens WHERE scene_id = ? AND vision = 1 ORDER BY id", (scene_id,)
        ).fetchall()
        if not row["vision_enabled"] or not viewers or not row["map_w"]:
            conn.execute("UPDATE scenes SET vision_polys = '[]' WHERE id = ?", (scene_id,))
            return
        segments = vision.blocking_segments(json.loads(row["walls"]))
        old = {p["token_id"]: p["points"] for p in json.loads(row["vision_polys"])}
        width, height = row["map_w"], row["map_h"]
        tolerance = max(1.0, row["grid_size"] / 50)
        viewers = [(v["id"], v["x"], v["y"]) for v in viewers]

    def compute():
        return [{"token_id": vid, "points": vision.visibility_polygon((x, y), segments, width, height, tolerance)}
                for vid, x, y in viewers]

    polys = await asyncio.to_thread(compute)
    with get_conn() as conn:
        row = conn.execute("SELECT fog_ops FROM scenes WHERE id = ?", (scene_id,)).fetchone()
        if row is None:
            return
        ops = json.loads(row["fog_ops"])
        for p in polys:
            if len(p["points"]) >= 3 and (force or old.get(p["token_id"]) != p["points"]):
                ops.append({"mode": "reveal", "shape": "poly", "points": p["points"], "radius": 0, "source": "vision"})
        conn.execute("UPDATE scenes SET vision_polys = ?, fog_ops = ? WHERE id = ?",
                     (json.dumps(polys), json.dumps(ops), scene_id))


def _is_player(combatant_id: int | None) -> bool:
    """Whether the combatant is a player character in the encounter the tracker shows."""
    return any(c["id"] == combatant_id and c["kind"] == "pc" for c in tracker.state["combatants"])


# ---------- scenes ----------

@app.get("/api/scenes")
def list_scenes():
    with get_conn() as conn:
        return live.scene_list(conn)


# ---------- campaign: the Kampagnenbuch's choice, the same in all three parts ----------

@app.get("/api/campaigns")
def list_campaigns_here():
    with get_conn() as conn:
        rows = conn.execute("SELECT id, name FROM campaigns ORDER BY id").fetchall()
        return {"campaigns": [row_to_dict(r) for r in rows], "current": current_campaign(conn)}


@app.put("/api/campaign")
def choose_campaign(body: CampaignChoice):
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM campaigns WHERE id = ?", (body.campaign_id,)).fetchone() is None:
            raise HTTPException(404, "campaign not found")
        conn.execute("INSERT INTO app_settings (key, value) VALUES ('campaign_id', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (json.dumps(body.campaign_id),))
    internal.campaign_changed()
    return {"ok": True}


# ---------- rules lookup: the Schnellzugriff panel ----------

# Quests of the open campaign (focus, status, the DM's notes): DM only, so not in public.py.
class QuestPatch(BaseModel):
    focus: Optional[bool] = None
    status: Optional[str] = None


class QuestNote(BaseModel):
    text: str


def _campaign_here() -> Optional[int]:
    with get_conn() as conn:
        return current_campaign(conn)


@app.get("/api/lookup-quests")
def api_lookup_quests():
    return kb.quests().quest_index(_campaign_here())


@app.get("/api/lookup-quests/{entry_id}")
def api_lookup_quest(entry_id: int):
    return kb.quests().quest_detail(_campaign_here(), entry_id)


@app.patch("/api/lookup-quests/{entry_id}")
async def api_patch_quest(entry_id: int, body: QuestPatch):
    q, campaign_id = kb.quests(), _campaign_here()
    if body.focus is not None:
        q.set_focus(campaign_id, entry_id, body.focus)
    if body.status is not None:
        await q.set_status(campaign_id, entry_id, body.status)
    return q.quest_detail(campaign_id, entry_id)


@app.post("/api/lookup-quests/{entry_id}/notes")
def api_add_quest_note(entry_id: int, body: QuestNote):
    return kb.quests().add_note(_campaign_here(), entry_id, body.text)


@app.delete("/api/lookup-quests/{entry_id}/notes/{note_id}")
def api_delete_quest_note(entry_id: int, note_id: int):
    return kb.quests().edit_note(_campaign_here(), entry_id, note_id, None)


# Riddles of the open campaign (riddles.py): DM only, so not in public.py. The beamer gets what the players
# may see through the Kampagnenbuch's handout display.
class RiddlePatch(BaseModel):
    hints: Optional[int] = None
    status: Optional[str] = None
    shown: Optional[bool] = None
    reveal: Optional[int] = None    # uncover the letter at that place of the solution (again: cover it)
    guess: Optional[str] = None     # an answer of the players
    reset: Optional[bool] = None    # start the riddle anew: no hints, letters or answers, open again


@app.get("/api/lookup-riddles")
def api_lookup_riddles():
    return kb.riddles().index(_campaign_here())


@app.get("/api/lookup-riddles/{entry_id}")
def api_lookup_riddle(entry_id: int):
    return kb.riddles().detail(_campaign_here(), entry_id)


@app.patch("/api/lookup-riddles/{entry_id}")
async def api_patch_riddle(entry_id: int, body: RiddlePatch):
    r, campaign_id = kb.riddles(), _campaign_here()
    result = None
    if any(v is not None for v in (body.hints, body.status, body.reveal, body.guess)) or body.reset:
        result = await r.update(campaign_id, entry_id, body.hints, body.status, body.reveal, body.guess, bool(body.reset))
    if body.shown is not None:
        await r.show(campaign_id, entry_id, body.shown)
    return {**r.detail(campaign_id, entry_id), "result": result}


@app.post("/api/lookup-riddles/{entry_id}/notes")
def api_add_riddle_note(entry_id: int, body: QuestNote):
    return kb.quests().add_note(_campaign_here(), entry_id, body.text)


@app.delete("/api/lookup-riddles/{entry_id}/notes/{note_id}")
def api_delete_riddle_note(entry_id: int, note_id: int):
    return kb.quests().edit_note(_campaign_here(), entry_id, note_id, None)


# Story (NPCs, places, chapters, factions of the open campaign): DM only, so not in public.py.
@app.get("/api/lookup-story")
def api_lookup_story():
    with get_conn() as conn:
        campaign_id = current_campaign(conn)
    return kb.story_index(campaign_id)


@app.get("/api/lookup-story/{entry_id}")
def api_lookup_story_detail(entry_id: int):
    with get_conn() as conn:
        campaign_id = current_campaign(conn)
    entry = kb.story_detail(campaign_id, entry_id)
    if entry.get("type") in MOOD_TYPES:
        # Its sound on the beamer (place_mood): its own, and where it comes from if it takes one.
        with get_conn() as conn:
            entry["audio"], entry["audio_from"] = place_mood(conn, entry_id)
    else:
        entry.pop("audio", None)
    return entry


@app.get("/api/lookup")
def api_lookup():
    return kb.lookup_index()


@app.get("/api/lookup/{kind}/{item_id}")
def api_lookup_detail(kind: str, item_id: int, feature: Optional[str] = None):
    return kb.lookup_detail(kind, item_id, feature)


@app.post("/api/scenes")
async def create_scene(body: SceneIn):
    with get_conn() as conn:
        order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM scenes").fetchone()["n"]
        scene_id = conn.execute(
            "INSERT INTO scenes (name, sort_order, campaign_id) VALUES (?, ?, ?)",
            (body.name, order, current_campaign(conn))
        ).lastrowid
        scene = live.scene_detail(conn, scene_id)
    await live.notify(scenes=True)
    return scene


@app.get("/api/scenes/{scene_id}")
def get_scene(scene_id: int):
    with get_conn() as conn:
        return _scene_or_404(conn, scene_id)


@app.patch("/api/scenes/{scene_id}")
async def patch_scene(scene_id: int, body: ScenePatch):
    fields = body.model_dump(exclude_none=True)
    with get_conn() as conn:
        scene = _scene_or_404(conn, scene_id)
        # A locked grid stays as it is, unless the same request unlocks it.
        if scene["grid_locked"] and GRID_FIELDS & fields.keys() and fields.get("grid_locked") is not False:
            raise HTTPException(409, _t("Das Raster ist gesperrt. Zuerst unter Einrichtung → Raster entsperren."))
        if "view_zoom" in fields:
            fields["view_zoom"] = min(8.0, max(0.05, fields["view_zoom"]))
        if "north" in fields:
            fields["north"] = fields["north"] % 360
        for key, value in fields.items():
            conn.execute(f"UPDATE scenes SET {key} = ? WHERE id = ?", (value, scene_id))
    if "vision_enabled" in fields:
        await update_vision(scene_id, force=True)
    await live.notify(scene_id=scene_id, scenes="name" in fields or "campaign_id" in fields)
    return {"ok": True}


@app.delete("/api/scenes/{scene_id}")
async def delete_scene(scene_id: int):
    with get_conn() as conn:
        scene = _scene_or_404(conn, scene_id)
        conn.execute("DELETE FROM scenes WHERE id = ?", (scene_id,))
        if get_settings(conn)["active_scene_id"] == scene_id:
            set_setting(conn, "active_scene_id", None)
        sound = _scene_audio(conn)
    if sound:
        await live.push_audio()
    for name in (scene["map_file"], scene["fog_base"], *(h.get("image") for h in scene["hidden_objects"])):
        if name:
            (MAP_DIR / name).unlink(missing_ok=True)
    await live.notify(scenes=True, settings=True)
    return {"ok": True}


@app.post("/api/scenes/{scene_id}/grid-reset")
async def reset_grid(scene_id: int):
    """Back to the grid of the imported file, and locked again."""
    with get_conn() as conn:
        scene = _scene_or_404(conn, scene_id)
        g = scene["grid_import"]
        if not g:
            raise HTTPException(409, _t("Diese Karte hat kein Raster aus einer importierten Datei."))
        conn.execute("UPDATE scenes SET grid_size = ?, grid_ox = ?, grid_oy = ?, grid_locked = 1 WHERE id = ?",
                     (g["size"], g.get("ox", 0), g.get("oy", 0), scene_id))
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.post("/api/scenes/{scene_id}/map")
async def upload_map(scene_id: int, filename: str, width: int, height: int, request: Request):
    ext = _image_ext(filename)
    body = await request.body()

    def store() -> None:  # a map is megabytes: written in a worker thread, the beamer keeps running
        with get_conn() as conn:
            scene = _scene_or_404(conn, scene_id)
            # A fresh name per upload, so browsers never show a cached older map.
            dest = MAP_DIR / f"scene-{scene_id}-{uuid4().hex[:8]}.{ext}"
            dest.write_bytes(body)
            conn.execute(
                "UPDATE scenes SET map_file = ?, map_w = ?, map_h = ?, view_x = ?, view_y = ?, grid_import = NULL, "
                "grid_locked = 0 WHERE id = ?",
                (dest.name, width, height, width / 2, height / 2, scene_id),
            )
            if (width, height) != (scene["map_w"], scene["map_h"]):
                # The fog image is sized to the old map; its ops stay, they are in map pixels.
                _drop_fog_base(conn, scene)
        if scene["map_file"]:
            (MAP_DIR / scene["map_file"]).unlink(missing_ok=True)

    await run_in_threadpool(store)
    await update_vision(scene_id, force=True)
    await live.notify(scene_id=scene_id, scenes=True)
    return {"ok": True}


def _sniff_image_ext(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    raise HTTPException(400, "Unbekanntes Bildformat in der .dd2vtt-Datei.")


WALL_KINDS = {"wall", "door", "secret", "window"}


def _north(value) -> int:
    """Where north is on a map from Wyrmforge 7 and later: degrees clockwise from the top, else 0."""
    try:
        return round(float(value)) % 360
    except (TypeError, ValueError):
        return 0


def _parse_uvtt(data: dict) -> dict:
    """One Universal VTT file (Dungeondraft .dd2vtt, Wyrmforge .uvtt) as the columns of a scene.

    Wyrmforge's extra field "wyrmforge" carries what Universal VTT can't: all wall kinds, rooms,
    switchable lights, darkness indoors/outdoors, weather, hidden objects, objects that throw shadows, where
    north is and its floor with the stairs.
    """
    try:
        res = data["resolution"]
        ppg = float(res["pixels_per_grid"])
        origin = res.get("map_origin") or {"x": 0, "y": 0}
        size = res["map_size"]
        image = base64.b64decode(data["image"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, _t("Keine gültige .dd2vtt/.uvtt-Datei."))
    width, height = round(size["x"] * ppg), round(size["y"] * ppg)

    def px(p):
        # UVTT coordinates are in grid units from the map origin.
        return [round((p["x"] - origin["x"]) * ppg, 1), round((p["y"] - origin["y"]) * ppg, 1)]

    def new_id():
        return uuid4().hex[:8]

    wf = data.get("wyrmforge") if isinstance(data.get("wyrmforge"), dict) else {}
    walls = []
    if isinstance(wf.get("walls"), list):
        for w in wf["walls"]:
            kind = w.get("kind") if w.get("kind") in WALL_KINDS else "wall"
            wall = {"id": new_id(), "a": px(w["a"]), "b": px(w["b"]), "kind": kind, "open": bool(w.get("open"))}
            if w.get("side") in (1, -1):
                wall["side"] = w["side"]
            walls.append(wall)
    else:
        for line in (data.get("line_of_sight") or []) + (data.get("objects_line_of_sight") or []):
            for p, q in zip(line, line[1:]):
                walls.append({"id": new_id(), "a": px(p), "b": px(q), "kind": "wall", "open": False})
        for portal in data.get("portals") or []:
            bounds = portal.get("bounds") or []
            if len(bounds) == 2:
                walls.append({"id": new_id(), "a": px(bounds[0]), "b": px(bounds[1]), "kind": "door",
                              "open": not portal.get("closed", True)})

    areas = [{"id": new_id(), "name": a.get("name") or _t("Bereich {n}", n=i + 1), "points": [px(p) for p in a["points"]],
              "outdoor": bool(a.get("outdoor")), "darkness": a.get("darkness")}
             for i, a in enumerate(wf.get("areas") or []) if len(a.get("points") or []) >= 3]
    lights = []
    for l in wf.get("lights") or []:
        x, y = px(l["position"])
        lights.append({"id": l.get("id") or new_id(), "x": x, "y": y, "bright": l.get("bright", 20), "dim": l.get("dim", 20),
                       "color": l.get("color", "#ffb35c"), "intensity": l.get("intensity", 1),
                       "effect": l.get("effect", "none"), "on": l.get("on", True) is not False,
                       # Wyrmforge 6 and later: the id of the object (caster) the light belongs to.
                       "obj": l["obj"] if isinstance(l.get("obj"), str) else bool(l.get("obj"))})
    casters = [{"id": c.get("id") or new_id(), "points": [px(p) for p in c["points"]],
                "height": c.get("height") if c.get("height") in ("low", "mid", "high") else "mid"}
               for c in wf.get("casters") or [] if len(c.get("points") or []) >= 3]
    lighting = {}
    if "darkness" in wf:
        lighting = {"darkness": wf.get("darkness", 0), "indoorDarkness": wf.get("indoorDarkness", 0),
                    "tint": wf.get("tint", "#141a2e"), "baked": bool(wf.get("baked"))}
    weather = wf.get("weather") if isinstance(wf.get("weather"), dict) else {}
    hidden = []
    for h in wf.get("hidden") or []:
        x, y = px(h["position"])
        sz = h.get("size") or {"x": 1, "y": 1}
        obj = {"id": new_id(), "name": h.get("name", ""), "x": x, "y": y, "w": round(sz["x"] * ppg, 1),
               "h": round(sz["y"] * ppg, 1), "rotation": h.get("rotation", 0), "revealed": False}
        # The object's own picture (Wyrmforge 0.1 and later), saved in _insert_scene.
        if h.get("image") and h.get("imageSize"):
            try:
                obj["_png"] = base64.b64decode(h["image"])
                obj["iw"], obj["ih"] = round(h["imageSize"]["x"] * ppg, 1), round(h["imageSize"]["y"] * ppg, 1)
            except (ValueError, KeyError, TypeError):
                obj.pop("_png", None)
        hidden.append(obj)
    floor = wf.get("floor") if isinstance(wf.get("floor"), dict) else {}
    links = []
    for l in floor.get("links") or []:
        x, y = px(l["position"])
        to = l.get("to") or {}
        tx, ty = px(to["position"]) if to.get("position") else (x, y)
        links.append({"id": l.get("id") or new_id(), "kind": l.get("kind", "stairs"), "x": x, "y": y,
                      "to_floor": to.get("floor"), "to_name": to.get("name", ""), "to_scene": None, "tx": tx, "ty": ty})
    return {
        "image": image, "width": width, "height": height, "ppg": ppg, "walls": walls, "areas": areas,
        "lights": lights, "lighting": lighting, "weather": weather, "hidden": hidden, "links": links,
        "casters": casters, "north": _north(wf.get("north")), "map_name": wf.get("name") or "", "floor_id": floor.get("id"), "floor_name": floor.get("name"),
        "floor_index": floor.get("index"),
    }


def _insert_scene(conn, sc: dict, name: str, building: str | None = None) -> int:
    ext = _sniff_image_ext(sc["image"])
    order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM scenes").fetchone()["n"]
    scene_id = conn.execute(
        "INSERT INTO scenes (name, sort_order, map_w, map_h, grid_size, view_x, view_y, walls, vision_enabled, "
        "campaign_id, areas, lights, lighting, weather, hidden_objects, links, casters, north, building, "
        "floor_index, floor_name, grid_import, grid_locked) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)",
        (name, order, sc["width"], sc["height"], sc["ppg"], sc["width"] / 2, sc["height"] / 2, json.dumps(sc["walls"]),
         1 if sc["walls"] else 0, current_campaign(conn), json.dumps(sc["areas"]), json.dumps(sc["lights"]),
         json.dumps(sc["lighting"]), json.dumps(sc["weather"]),
         json.dumps([{k: v for k, v in h.items() if k != "_png"} for h in sc["hidden"]]), json.dumps(sc["links"]),
         json.dumps(sc["casters"]), sc["north"], building, sc["floor_index"] if building else None, sc["floor_name"] if building else None,
         json.dumps({"size": sc["ppg"], "ox": 0, "oy": 0})),
    ).lastrowid
    dest = MAP_DIR / f"scene-{scene_id}-{uuid4().hex[:8]}.{ext}"
    dest.write_bytes(sc["image"])
    conn.execute("UPDATE scenes SET map_file = ? WHERE id = ?", (dest.name, scene_id))
    # Pictures of hidden objects next to the map, to show once revealed.
    if any("_png" in h for h in sc["hidden"]):
        for h in sc["hidden"]:
            png = h.pop("_png", None)
            if png and png[:8] == b"\x89PNG\r\n\x1a\n":
                pic = MAP_DIR / f"scene-{scene_id}-hidden-{h['id']}.png"
                pic.write_bytes(png)
                h["image"] = pic.name
        conn.execute("UPDATE scenes SET hidden_objects = ? WHERE id = ?", (json.dumps(sc["hidden"]), scene_id))
    return scene_id


@app.post("/api/scenes/import-uvtt")
async def import_uvtt(filename: str, request: Request):
    """New scenes from Universal VTT: one .dd2vtt/.uvtt file (Dungeondraft, Wyrmforge), or Wyrmforge's ZIP
    with one .uvtt per floor, which become the floors of one building with their stairs linked."""
    body = await request.body()
    # Unpacking, decoding the pictures and writing the scenes in a worker thread: a file is megabytes.
    result, scenes = await run_in_threadpool(_import_uvtt, filename, body)
    await live.notify(scenes=True)
    count = lambda key, pred=lambda x: True: sum(sum(1 for x in sc[key] if pred(x)) for sc in scenes)  # noqa: E731
    return {
        **result,
        "walls": count("walls", lambda w: w["kind"] != "door"),
        "doors": count("walls", lambda w: w["kind"] == "door"),
        "areas": count("areas"), "lights": count("lights"), "links": count("links"),
    }


def _import_uvtt(filename: str, body: bytes) -> tuple[dict, list[dict]]:
    stem = filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip()
    files = []
    if body[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(body)) as z:
                for info in z.infolist():
                    if info.filename.lower().endswith((".uvtt", ".dd2vtt", ".df2vtt")) and not info.is_dir():
                        files.append(json.loads(z.read(info)))
        except (zipfile.BadZipFile, ValueError):
            raise HTTPException(400, _t("Keine gültige ZIP-Datei."))
        if not files:
            raise HTTPException(400, _t("In der ZIP-Datei ist keine .uvtt-Datei."))
    else:
        try:
            files.append(json.loads(body))
        except ValueError:
            raise HTTPException(400, _t("Keine gültige .dd2vtt/.uvtt-Datei."))
    scenes = [_parse_uvtt(d) for d in files]
    # Floors from the lowest up; a single file is a plain scene.
    scenes.sort(key=lambda sc: sc["floor_index"] if isinstance(sc["floor_index"], int) else 0)
    building = uuid4().hex[:12] if len(scenes) > 1 else None
    ids = []
    with get_conn() as conn:
        for sc in scenes:
            base = sc["map_name"] or stem or "Dungeondraft-Karte"
            name = f"{base} – {sc['floor_name']}" if building and sc["floor_name"] else base
            ids.append(_insert_scene(conn, sc, name, building))
        # Stairs: Wyrmforge's floor ids become the scenes they were imported into.
        by_floor = {sc["floor_id"]: sid for sc, sid in zip(scenes, ids) if sc["floor_id"]}
        for sc, sid in zip(scenes, ids):
            if not sc["links"]:
                continue
            for link in sc["links"]:
                link["to_scene"] = by_floor.get(link["to_floor"])
            conn.execute("UPDATE scenes SET links = ? WHERE id = ?", (json.dumps(sc["links"]), sid))
    return {"id": ids[0], "ids": ids, "floors": len(ids)}, scenes


# ---------- walls and doors ----------

@app.post("/api/scenes/{scene_id}/walls")
async def add_walls(scene_id: int, body: WallsIn):
    with get_conn() as conn:
        walls = _scene_or_404(conn, scene_id)["walls"]
        for s in body.segments:
            walls.append({"id": uuid4().hex[:8], "a": s.a, "b": s.b, "kind": s.kind, "open": False})
        _save_walls(conn, scene_id, walls)
    await update_vision(scene_id)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.delete("/api/scenes/{scene_id}/walls")
async def clear_walls(scene_id: int):
    with get_conn() as conn:
        _scene_or_404(conn, scene_id)
        _save_walls(conn, scene_id, [])
    await update_vision(scene_id)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.delete("/api/scenes/{scene_id}/walls/{wall_id}")
async def delete_wall(scene_id: int, wall_id: str):
    with get_conn() as conn:
        walls = [w for w in _scene_or_404(conn, scene_id)["walls"] if w["id"] != wall_id]
        _save_walls(conn, scene_id, walls)
    await update_vision(scene_id)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.post("/api/scenes/{scene_id}/walls/{wall_id}/toggle")
async def toggle_door(scene_id: int, wall_id: str):
    with get_conn() as conn:
        walls = _scene_or_404(conn, scene_id)["walls"]
        door = next((w for w in walls if w["id"] == wall_id and w["kind"] in ("door", "secret")), None)
        if door is None:
            raise HTTPException(404, "door not found")
        door["open"] = not door.get("open")
        _save_walls(conn, scene_id, walls)
    await update_vision(scene_id)
    await live.notify(scene_id=scene_id)
    return {"open": door["open"]}


# ---------- light (maps from Wyrmforge) ----------

@app.patch("/api/scenes/{scene_id}/lighting")
async def patch_lighting(scene_id: int, body: LightingPatch):
    """Time of day on the table: darkness outdoors and indoors (0 day ... 1 pitch dark)."""
    with get_conn() as conn:
        lighting = _scene_or_404(conn, scene_id)["lighting"]
        for key, value in body.model_dump(exclude_none=True).items():
            lighting[key] = min(1.0, max(0.0, value))
        lighting.setdefault("tint", "#141a2e")
        conn.execute("UPDATE scenes SET lighting = ? WHERE id = ?", (json.dumps(lighting), scene_id))
    await live.notify(scene_id=scene_id)
    return lighting


@app.post("/api/scenes/{scene_id}/lights/{light_id}/toggle")
async def toggle_light(scene_id: int, light_id: str):
    """Put out a torch, light it again."""
    with get_conn() as conn:
        lights = _scene_or_404(conn, scene_id)["lights"]
        light = next((l for l in lights if l["id"] == light_id), None)
        if light is None:
            raise HTTPException(404, "light not found")
        light["on"] = not light.get("on", True)
        conn.execute("UPDATE scenes SET lights = ? WHERE id = ?", (json.dumps(lights), scene_id))
    await live.notify(scene_id=scene_id)
    return {"on": light["on"]}


# ---------- floors (maps from Wyrmforge with stairs) ----------

def _follow_floor_view(conn, from_id: int | None, to_id: int | None) -> bool:
    """Another floor of the same building on the beamer: it shows the same part of the map (the floors
    lie on top of each other), so the players keep looking at the same spot. True if it was carried over."""
    if from_id is None or to_id is None or from_id == to_id:
        return False
    rows = {r["id"]: r for r in conn.execute(
        "SELECT id, building, view_x, view_y, view_zoom FROM scenes WHERE id IN (?, ?)", (from_id, to_id))}
    a, b = rows.get(from_id), rows.get(to_id)
    if not a or not b or not a["building"] or a["building"] != b["building"]:
        return False
    conn.execute("UPDATE scenes SET view_x = ?, view_y = ?, view_zoom = ? WHERE id = ?",
                 (a["view_x"], a["view_y"], a["view_zoom"], to_id))
    return True


# Tokens this close to a stair (in grid cells) go with it.
LINK_REACH = 1.5


@app.post("/api/scenes/{scene_id}/links/{link_id}/go")
async def go_link(scene_id: int, link_id: str):
    """Up or down the stairs: the tokens standing at it move to the other floor, to the stair's other end
    (keeping their places around it); if this floor is on the beamer, the beamer follows."""
    with get_conn() as conn:
        scene = _scene_or_404(conn, scene_id)
        link = next((l for l in scene["links"] if l["id"] == link_id), None)
        if link is None:
            raise HTTPException(404, "link not found")
        target = link.get("to_scene")
        if target is None or conn.execute("SELECT 1 FROM scenes WHERE id = ?", (target,)).fetchone() is None:
            raise HTTPException(409, _t("Das Stockwerk, zu dem dieser Übergang führt, gibt es nicht mehr."))
        reach = LINK_REACH * scene["grid_size"]
        moved = [t for t in scene["tokens"] if math.hypot(t["x"] - link["x"], t["y"] - link["y"]) <= reach]
        for t in moved:
            conn.execute("UPDATE tokens SET scene_id = ?, x = ?, y = ? WHERE id = ?",
                         (target, link["tx"] + t["x"] - link["x"], link["ty"] + t["y"] - link["y"], t["id"]))
        follow = moved and get_settings(conn)["active_scene_id"] == scene_id
        if follow:
            _follow_floor_view(conn, scene_id, target)
            set_setting(conn, "active_scene_id", target)
        sound = _scene_audio(conn)
    if sound:
        await live.push_audio()
    if moved:
        await update_vision(scene_id)
        await update_vision(target)
    await live.notify(scene_id=scene_id, settings=bool(follow))
    await live.notify(scene_id=target)
    return {"scene_id": target, "moved": len(moved), "beamer": bool(follow)}


# ---------- hidden objects (maps from Wyrmforge) ----------

@app.post("/api/scenes/{scene_id}/hidden/{object_id}/toggle")
async def toggle_hidden(scene_id: int, object_id: str):
    """Reveal a hidden object (a trap) to the players, or hide it again."""
    with get_conn() as conn:
        objects = _scene_or_404(conn, scene_id)["hidden_objects"]
        obj = next((o for o in objects if o.get("id") == object_id), None)
        if obj is None:
            raise HTTPException(404, "object not found")
        if not obj.get("image"):
            raise HTTPException(409, _t("Für dieses Objekt fehlt das Bild. Die Karte in Wyrmforge neu exportieren und importieren."))
        obj["revealed"] = not obj.get("revealed")
        conn.execute("UPDATE scenes SET hidden_objects = ? WHERE id = ?", (json.dumps(objects), scene_id))
    await live.notify(scene_id=scene_id)
    return {"revealed": obj["revealed"]}


# ---------- weather ----------

@app.patch("/api/scenes/{scene_id}/weather")
async def patch_weather(scene_id: int, body: WeatherPatch):
    """Fog, rain, snow (0 ... 1) and wind on the beamer, for any scene."""
    with get_conn() as conn:
        weather = _scene_or_404(conn, scene_id)["weather"]
        for key, value in body.model_dump(exclude_none=True).items():
            if key == "windFrom":
                value = value % 360
            elif key != "fogColor":
                value = min(1.0, max(0.0, value))
            weather[key] = value
        # Set by hand on the table: no longer the still picture of an export.
        weather.pop("baked", None)
        conn.execute("UPDATE scenes SET weather = ? WHERE id = ?", (json.dumps(weather), scene_id))
        sound = _scene_audio(conn)
    await live.notify(scene_id=scene_id)
    if sound:
        await live.push_audio()
    return weather


@app.post("/api/lightning")
async def lightning():
    await live.flash()
    await _thunder()
    return {"ok": True}


# ---------- fog of war ----------

@app.post("/api/scenes/{scene_id}/fog")
async def add_fog_op(scene_id: int, op: FogOp):
    with get_conn() as conn:
        scene = _scene_or_404(conn, scene_id)
        ops = scene["fog_ops"]
        if op.shape == "all":
            # Covers everything below it, so older ops and the fog image are dead weight.
            ops = []
            _drop_fog_base(conn, scene)
        ops.append(op.model_dump())
        _save_fog(conn, scene_id, ops)
    if op.shape == "all" and op.mode == "hide":
        # Whatever the vision tokens see right now stays open.
        await update_vision(scene_id, force=True)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.post("/api/scenes/{scene_id}/fog/compact")
async def compact_fog(scene_id: int, count: int, base: str, request: Request):
    """Replace the first `count` fog ops by a mask image the DM view drew from them.

    Vision tokens add an op with every step, and the whole list goes to every view on
    each change, so long explorations would slow everything down. `base` is the fog
    image the mask was drawn on; if the fog changed underneath meanwhile, nothing happens.
    """
    data = await request.body()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise HTTPException(400, "Das Fog-Bild muss ein PNG sein.")
    with get_conn() as conn:
        scene = _scene_or_404(conn, scene_id)
        if (scene["fog_base"] or "") != base or not 0 < count <= len(scene["fog_ops"]):
            raise HTTPException(409, _t("Der Fog hat sich inzwischen geändert."))
        dest = MAP_DIR / f"fog-{scene_id}-{uuid4().hex[:8]}.png"
        dest.write_bytes(data)
        conn.execute("UPDATE scenes SET fog_base = ?, fog_ops = ? WHERE id = ?",
                     (dest.name, json.dumps(scene["fog_ops"][count:]), scene_id))
    if scene["fog_base"]:
        (MAP_DIR / scene["fog_base"]).unlink(missing_ok=True)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.post("/api/scenes/{scene_id}/fog/undo")
async def undo_fog(scene_id: int):
    with get_conn() as conn:
        ops = _scene_or_404(conn, scene_id)["fog_ops"]
        if ops:
            ops.pop()
        _save_fog(conn, scene_id, ops)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.post("/api/scenes/{scene_id}/areas")
async def add_area(scene_id: int, body: AreaIn):
    with get_conn() as conn:
        areas = _scene_or_404(conn, scene_id)["areas"]
        areas.append({"id": uuid4().hex[:8], "name": body.name, "points": body.points})
        conn.execute("UPDATE scenes SET areas = ? WHERE id = ?", (json.dumps(areas), scene_id))
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.delete("/api/scenes/{scene_id}/areas/{area_id}")
async def delete_area(scene_id: int, area_id: str):
    with get_conn() as conn:
        areas = [a for a in _scene_or_404(conn, scene_id)["areas"] if a["id"] != area_id]
        conn.execute("UPDATE scenes SET areas = ? WHERE id = ?", (json.dumps(areas), scene_id))
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.patch("/api/scenes/{scene_id}/areas/{area_id}")
async def patch_area(scene_id: int, area_id: str, body: AreaPatch):
    with get_conn() as conn:
        areas = _scene_or_404(conn, scene_id)["areas"]
        area = next((a for a in areas if a["id"] == area_id), None)
        if area is None:
            raise HTTPException(404, "area not found")
        if "sound" in body.model_fields_set:
            if body.sound is not None and not _audio_items(conn, [body.sound]):
                raise HTTPException(404, "audio not found")
            area["sound"] = body.sound
        conn.execute("UPDATE scenes SET areas = ? WHERE id = ?", (json.dumps(areas), scene_id))
    await live.notify(scene_id=scene_id)
    return area


async def _area_sound(scene_id: int, area: dict) -> None:
    """A revealed room's sound, on the beamer's scene only: an effect once, ambience or music as by ▶."""
    with get_conn() as conn:
        shown = _shown_scene(conn)
        items = _audio_items(conn, [area.get("sound")])
    if not items or shown is None or shown["id"] != scene_id:
        return
    item = next(iter(items.values()))
    await live.push_audio(effect=audio.play(item))


@app.post("/api/scenes/{scene_id}/areas/{area_id}/reveal")
async def reveal_area(scene_id: int, area_id: str):
    with get_conn() as conn:
        scene = _scene_or_404(conn, scene_id)
        area = next((a for a in scene["areas"] if a["id"] == area_id), None)
        if area is None:
            raise HTTPException(404, "area not found")
        ops = scene["fog_ops"] + [{"mode": "reveal", "shape": "poly", "points": area["points"], "radius": 0}]
        _save_fog(conn, scene_id, ops)
    await live.notify(scene_id=scene_id)
    await _area_sound(scene_id, area)
    return {"ok": True}


# ---------- notes (DM only) ----------

NOTE_MAX = 5000  # characters per note


def _save_notes(conn, scene_id: int, notes: list) -> None:
    conn.execute("UPDATE scenes SET notes = ? WHERE id = ?", (json.dumps(notes), scene_id))


@app.post("/api/scenes/{scene_id}/notes")
async def add_note(scene_id: int, body: NoteIn):
    note = {"id": uuid4().hex[:8], **body.model_dump()}
    note["text"] = note["text"][:NOTE_MAX]
    with get_conn() as conn:
        notes = _scene_or_404(conn, scene_id)["notes"]
        notes.append(note)
        _save_notes(conn, scene_id, notes)
    await live.notify(scene_id=scene_id)
    return note


@app.patch("/api/scenes/{scene_id}/notes/{note_id}")
async def patch_note(scene_id: int, note_id: str, body: NotePatch):
    fields = body.model_dump(exclude_none=True)
    if "text" in fields:
        fields["text"] = fields["text"][:NOTE_MAX]
    with get_conn() as conn:
        notes = _scene_or_404(conn, scene_id)["notes"]
        note = next((n for n in notes if n["id"] == note_id), None)
        if note is None:
            raise HTTPException(404, "note not found")
        note.update(fields)
        _save_notes(conn, scene_id, notes)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.delete("/api/scenes/{scene_id}/notes/{note_id}")
async def delete_note(scene_id: int, note_id: str):
    with get_conn() as conn:
        notes = [n for n in _scene_or_404(conn, scene_id)["notes"] if n["id"] != note_id]
        _save_notes(conn, scene_id, notes)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


# ---------- spell areas ----------

def _save_templates(conn, scene_id: int, templates: list) -> None:
    conn.execute("UPDATE scenes SET templates = ? WHERE id = ?", (json.dumps(templates), scene_id))


def _check_template_size(fields: dict) -> None:
    for key in ("size", "width"):
        if fields.get(key) is not None and not 0 < fields[key] <= 1000:
            raise HTTPException(400, _t("Grösse und Breite müssen zwischen 0 und 1000 ft liegen."))


@app.post("/api/scenes/{scene_id}/templates")
async def add_template(scene_id: int, body: TemplateIn):
    if body.shape not in TEMPLATE_SHAPES:
        raise HTTPException(400, f"unknown shape: {body.shape}")
    _check_template_size(body.model_dump())
    template = {"id": uuid4().hex[:8], **body.model_dump()}
    with get_conn() as conn:
        templates = _scene_or_404(conn, scene_id)["templates"]
        templates.append(template)
        _save_templates(conn, scene_id, templates)
    await live.notify(scene_id=scene_id)
    return template


@app.patch("/api/scenes/{scene_id}/templates/{template_id}")
async def patch_template(scene_id: int, template_id: str, body: TemplatePatch):
    fields = body.model_dump(exclude_none=True)
    _check_template_size(fields)
    with get_conn() as conn:
        templates = _scene_or_404(conn, scene_id)["templates"]
        template = next((t for t in templates if t["id"] == template_id), None)
        if template is None:
            raise HTTPException(404, "template not found")
        template.update(fields)
        _save_templates(conn, scene_id, templates)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.delete("/api/scenes/{scene_id}/templates/{template_id}")
async def delete_template(scene_id: int, template_id: str):
    with get_conn() as conn:
        templates = [t for t in _scene_or_404(conn, scene_id)["templates"] if t["id"] != template_id]
        _save_templates(conn, scene_id, templates)
    await live.notify(scene_id=scene_id)
    return {"ok": True}


@app.delete("/api/scenes/{scene_id}/templates")
async def clear_templates(scene_id: int):
    with get_conn() as conn:
        _scene_or_404(conn, scene_id)
        _save_templates(conn, scene_id, [])
    await live.notify(scene_id=scene_id)
    return {"ok": True}


# ---------- tokens ----------

@app.post("/api/scenes/{scene_id}/tokens")
async def create_token(scene_id: int, body: TokenIn):
    with get_conn() as conn:
        _scene_or_404(conn, scene_id)
        link = links.link_fields(conn, body.combatant_id)
        token_id = conn.execute(
            "INSERT INTO tokens (scene_id, name, x, y, size, color, image, combatant_id, on_player, character_id, "
            "encounter_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (scene_id, body.name, body.x, body.y, body.size, body.color, body.image,
             body.combatant_id, int(body.on_player), link["character_id"], link["encounter_id"]),
        ).lastrowid
        token = row_to_dict(conn.execute("SELECT * FROM tokens WHERE id = ?", (token_id,)).fetchone())
    await live.notify(scene_id=scene_id)
    return token


@app.post("/api/scenes/{scene_id}/tokens/from-tracker")
async def tokens_from_tracker(scene_id: int):
    """One token per combatant in the tracker's displayed encounter that has none here yet. The party's
    tokens from an earlier encounter are taken over where they stand."""
    with get_conn() as conn:
        links.follow_encounter(conn)
        scene = _scene_or_404(conn, scene_id)
        linked = {t["combatant_id"] for t in scene["tokens"]}
        missing = [c for c in tracker.state["combatants"] if c["id"] not in linked]
        g = scene["grid_size"]
        # Lay them out in a row around the player viewport centre, snapped to cell centres.
        cols = max(1, math.ceil(math.sqrt(len(missing))))
        for i, c in enumerate(missing):
            col, row = i % cols, i // cols
            x = scene["grid_ox"] + (math.floor((scene["view_x"] - scene["grid_ox"]) / g) + col + 0.5) * g
            y = scene["grid_oy"] + (math.floor((scene["view_y"] - scene["grid_oy"]) / g) + row + 0.5) * g
            conn.execute(
                "INSERT INTO tokens (scene_id, name, x, y, color, image, combatant_id, on_player, character_id, "
                "encounter_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (scene_id, c["name"], x, y, "#2e86c1" if c["kind"] == "pc" else "#c0392b", c["avatar"], c["id"],
                 # PCs usually stand on the table as miniatures.
                 0 if c["kind"] == "pc" else 1, c.get("character_id") if c["kind"] == "pc" else None,
                 None if c["kind"] == "pc" else tracker.state["encounter_id"]),
            )
    await live.notify(scene_id=scene_id)
    return {"added": len(missing)}


@app.delete("/api/scenes/{scene_id}/tokens")
async def clear_tokens(scene_id: int):
    """Remove every token of the scene, seeing player tokens included."""
    with get_conn() as conn:
        _scene_or_404(conn, scene_id)
        removed = conn.execute("DELETE FROM tokens WHERE scene_id = ?", (scene_id,)).rowcount
    await update_vision(scene_id)
    await live.notify(scene_id=scene_id)
    return {"removed": removed}


@app.delete("/api/scenes/{scene_id}/tokens/encounter")
async def clear_encounter_tokens(scene_id: int):
    """After a fight: the monsters of the encounter the tracker shows go, the party and the fights set
    up for later stay."""
    encounter_id = _tracker_encounter_id()
    with get_conn() as conn:
        _scene_or_404(conn, scene_id)
        removed = conn.execute("DELETE FROM tokens WHERE scene_id = ? AND encounter_id = ?",
                               (scene_id, encounter_id)).rowcount
    await live.notify(scene_id=scene_id)
    return {"removed": removed}


@app.patch("/api/tokens/{token_id}")
async def patch_token(token_id: int, body: TokenPatch):
    fields = body.model_dump(exclude_unset=True)
    with get_conn() as conn:
        row = conn.execute("SELECT scene_id, combatant_id, vision FROM tokens WHERE id = ?", (token_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "token not found")
        combatant_id = fields.get("combatant_id", row["combatant_id"])
        if fields.get("vision") and not _is_player(combatant_id):
            raise HTTPException(400, _t("Sicht gibt es nur für Tokens, die mit einem Spielercharakter verknüpft sind."))
        # Linked to someone else: the token keeps its sight only if that is a player character too.
        if "combatant_id" in fields and row["vision"] and "vision" not in fields and not _is_player(combatant_id):
            fields["vision"] = False
        if "combatant_id" in fields:
            fields.update(links.link_fields(conn, combatant_id))
        for key, value in fields.items():
            if key in ("on_player", "vision"):
                value = int(value)
            conn.execute(f"UPDATE tokens SET {key} = ? WHERE id = ?", (value, token_id))
        viewer = bool(fields.get("vision", row["vision"]))
    if "vision" in fields or (viewer and ("x" in fields or "y" in fields)):
        await update_vision(row["scene_id"])
    await live.notify(scene_id=row["scene_id"])
    return {"ok": True}


@app.delete("/api/tokens/{token_id}")
async def delete_token(token_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT scene_id, vision FROM tokens WHERE id = ?", (token_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "token not found")
        conn.execute("DELETE FROM tokens WHERE id = ?", (token_id,))
    if row["vision"]:
        await update_vision(row["scene_id"])
    await live.notify(scene_id=row["scene_id"])
    return {"ok": True}


@app.post("/api/token-images")
async def upload_token_image(filename: str, request: Request):
    ext = _image_ext(filename)
    dest = TOKEN_DIR / f"{uuid4().hex[:12]}.{ext}"
    dest.write_bytes(await request.body())
    return {"url": f"/tokens/{dest.name}"}


# ---------- beamer images (shown instead of the battlemap) ----------

@app.get("/api/beamer-images")
def list_beamer_images():
    with get_conn() as conn:
        return live.beamer_image_list(conn)


@app.post("/api/beamer-images")
async def upload_beamer_image(filename: str, name: str, request: Request):
    ext = _image_ext(filename)
    body = await request.body()
    with get_conn() as conn:
        order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM beamer_images").fetchone()["n"]
        dest = BEAMER_IMG_DIR / f"{uuid4().hex[:12]}.{ext}"
        dest.write_bytes(body)
        image_id = conn.execute(
            "INSERT INTO beamer_images (name, file, sort_order) VALUES (?, ?, ?)",
            (name or filename, dest.name, order),
        ).lastrowid
    await live.notify(images=True)
    return {"id": image_id, "name": name or filename, "url": f"/beamer-images/{dest.name}"}


@app.patch("/api/beamer-images/{image_id}")
async def rename_beamer_image(image_id: int, body: BeamerImagePatch):
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM beamer_images WHERE id = ?", (image_id,)).fetchone() is None:
            raise HTTPException(404, "image not found")
        conn.execute("UPDATE beamer_images SET name = ? WHERE id = ?", (body.name, image_id))
    await live.notify(images=True)
    return {"ok": True}


@app.delete("/api/beamer-images/{image_id}")
async def delete_beamer_image(image_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT file FROM beamer_images WHERE id = ?", (image_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "image not found")
        conn.execute("DELETE FROM beamer_images WHERE id = ?", (image_id,))
        was_active = get_settings(conn)["active_beamer_image_id"] == image_id
        if was_active:
            set_setting(conn, "active_beamer_image_id", None)
    (BEAMER_IMG_DIR / row["file"]).unlink(missing_ok=True)
    await live.notify(images=True, settings=was_active)
    return {"ok": True}


# ---------- sound on the beamer (audio.py) ----------

def _audio_item(conn, audio_id: int) -> dict:
    row = conn.execute("SELECT * FROM audio_files WHERE id = ?", (audio_id,)).fetchone()
    if row is None:
        raise HTTPException(404, _t("Sound nicht gefunden."))
    return audio.entry(row)


@app.get("/api/audio")
def list_audio():
    with get_conn() as conn:
        return {"files": audio.library(conn), "state": audio.state(*_audio_mix(conn))}


@app.post("/api/audio")
async def upload_audio(filename: str, request: Request, name: str = "", kind: str = "music",
                       duration: Optional[float] = None):
    """A sound file as the request body. Music and ambience loop unless changed, effects play once."""
    ext = (filename or "").rsplit(".", 1)[-1].lower()
    if ext not in audio.AUDIO_EXTS:
        raise HTTPException(400, _t("Dieses Audioformat wird nicht unterstützt: {ext}", ext=ext))
    if kind not in audio.KINDS:
        raise HTTPException(422, "kind must be music, ambience or effect")
    body = await request.body()
    if not body:
        raise HTTPException(400, _t("Die Datei ist leer."))
    if duration is not None and not (0 < duration < 86400):
        duration = None
    name = name.strip() or filename.rsplit(".", 1)[0].replace("_", " ")
    dest = AUDIO_DIR / f"{uuid4().hex[:12]}.{ext}"

    def store() -> int:
        dest.write_bytes(audio.strip_id3(body) if ext == "mp3" else body)
        with get_conn() as conn:
            order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM audio_files").fetchone()["n"]
            return conn.execute(
                "INSERT INTO audio_files (name, file, kind, loop, duration, sort_order) VALUES (?, ?, ?, ?, ?, ?)",
                (name, dest.name, kind, 0 if kind == "effect" else 1, duration, order)).lastrowid

    audio_id = await run_in_threadpool(store)
    await live.push_audio(files=True)
    with get_conn() as conn:
        return _audio_item(conn, audio_id)


@app.patch("/api/audio/{audio_id}")
async def patch_audio(audio_id: int, body: AudioPatch):
    fields = body.model_dump(exclude_unset=True, exclude_none=True)
    with get_conn() as conn:
        before = _audio_item(conn, audio_id)
        if fields:
            sets = ", ".join(f"{k} = ?" for k in fields)
            conn.execute(f"UPDATE audio_files SET {sets} WHERE id = ?", (*fields.values(), audio_id))
        item = _audio_item(conn, audio_id)
    # Another kind plays by other rules (one piece of music, effects only once): it starts again by hand.
    if item["kind"] != before["kind"]:
        audio.stop(audio_id)
    else:
        audio.changed(item)
    await live.push_audio(files=True)
    return item


@app.delete("/api/audio/{audio_id}")
async def delete_audio(audio_id: int):
    with get_conn() as conn:
        item = _audio_item(conn, audio_id)
        conn.execute("DELETE FROM audio_files WHERE id = ?", (audio_id,))
        _forget_audio(conn, audio_id)
    audio.stop(audio_id)
    (AUDIO_DIR / item["file"]).unlink(missing_ok=True)
    await live.push_audio(files=True)
    return {"ok": True}


async def _audio_play(audio_id: int) -> dict:
    with get_conn() as conn:
        item = _audio_item(conn, audio_id)
    effect = audio.play(item)
    await live.push_audio(effect=effect)
    return {"ok": True, "name": item["name"], "playing": True}


async def _audio_stop(audio_id: int) -> dict:
    with get_conn() as conn:
        item = _audio_item(conn, audio_id)
    audio.stop(audio_id)
    await live.push_audio()
    return {"ok": True, "name": item["name"], "playing": False}


async def _audio_toggle(audio_id: int) -> dict:
    """Stops what plays, starts what doesn't; an effect always plays (it isn't kept, so it never "plays")."""
    return await (_audio_stop(audio_id) if audio.is_playing(audio_id) else _audio_play(audio_id))


async def _audio_stop_all() -> dict:
    audio.stop_all()
    await live.push_audio()
    return {"ok": True}


@app.post("/api/audio/{audio_id}/play")
async def audio_play(audio_id: int):
    return await _audio_play(audio_id)


@app.post("/api/audio/{audio_id}/stop")
async def audio_stop(audio_id: int):
    return await _audio_stop(audio_id)


@app.post("/api/audio/{audio_id}/toggle")
async def audio_toggle(audio_id: int):
    return await _audio_toggle(audio_id)


@app.post("/api/audio-stop-all")
async def audio_stop_all():
    return await _audio_stop_all()


_audio_mix = live.audio_mix


def _set_levels(conn, changes: dict) -> dict:
    levels = {**get_settings(conn)["audio_levels"], **changes}
    levels = {k: round(min(1.0, max(0.0, float(v))), 2) for k, v in levels.items() if k in audio.KINDS}
    set_setting(conn, "audio_levels", levels)
    return levels


@app.patch("/api/audio-levels")
async def patch_audio_levels(body: AudioLevels):
    with get_conn() as conn:
        levels = _set_levels(conn, body.model_dump(exclude_none=True))
    await live.push_audio()
    return levels


# A scene's sound: its mood (scenes.audio) and its weather (settings.audio_weather), see audio.py.

def _audio_items(conn, ids) -> dict[int, dict]:
    """The files of these ids that still exist."""
    ids = [i for i in ids if isinstance(i, int)]
    if not ids:
        return {}
    rows = conn.execute(f"SELECT * FROM audio_files WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
    return {r["id"]: audio.entry(r) for r in rows}


def _mood_items(conn, mood: dict) -> tuple[dict | None, list[dict]]:
    ambience = [i for i in (mood.get("ambience") or []) if isinstance(i, int)]
    items = _audio_items(conn, [mood.get("music"), *ambience])
    return items.get(mood.get("music")), [items[i] for i in ambience if i in items]


def _shown_scene(conn) -> dict | None:
    """The scene the beamer shows (not while it shows the title screen or a picture): id, weather, audio."""
    settings = get_settings(conn)
    if settings["title_screen"] or settings["active_beamer_image_id"] is not None:
        return None
    if settings["active_scene_id"] is None:
        return None
    row = conn.execute("SELECT id, weather, audio FROM scenes WHERE id = ?", (settings["active_scene_id"],)).fetchone()
    if row is None:
        return None
    return {"id": row["id"], "weather": json.loads(row["weather"] or "{}"), "audio": json.loads(row["audio"] or "{}")}


# Weather this strong (0..1) plays its sound this loud: rain you can hear from the first drops on.
def _weather_gain(strength: float) -> float:
    return round(0.35 + 0.65 * min(1.0, max(0.0, strength)), 2)


def _scene_audio(conn) -> bool:
    """The sound follows the scene on the beamer: its mood when it comes up (if set to start by itself), its
    weather (rain, wind) all the time. Call after the scene on the beamer or its weather may have changed.
    Returns whether what plays changed (then live.push_audio())."""
    scene = _shown_scene(conn)
    changed = False
    if audio.shown(scene["id"] if scene else None) and scene["audio"].get("auto"):
        music, ambience = _mood_items(conn, scene["audio"])
        if music or ambience:
            audio.mood(music, ambience)
            changed = True
    sounds: dict[int, tuple[dict, float]] = {}
    w = scene["weather"] if scene else {}
    # Wind only blows audibly with weather to see (fog, rain, snow); every scene has a little by default.
    if any((w.get(k) or 0) > 0 for k in ("fog", "rain", "snow")):
        chosen = get_settings(conn)["audio_weather"]
        items = _audio_items(conn, [chosen.get("rain"), chosen.get("wind")])
        for key, strength in (("rain", w.get("rain") or 0), ("wind", w.get("wind", 0.3) or 0)):
            item = items.get(chosen.get(key))
            if item and strength > 0:
                sounds[item["id"]] = (item, max(_weather_gain(strength), sounds.get(item["id"], (None, 0))[1]))
    return audio.weather(sounds) or changed


def _forget_audio(conn, audio_id: int) -> None:
    """A deleted file leaves the moods (scenes, places, fights) and the weather sounds."""
    for table in ("scenes", "entries", "encounters"):
        for row in conn.execute(f"SELECT id, audio FROM {table} WHERE audio != '{{}}'").fetchall():
            mood = json.loads(row["audio"])
            new = {**mood, "music": None if mood.get("music") == audio_id else mood.get("music"),
                   "ambience": [i for i in mood.get("ambience") or [] if i != audio_id]}
            if new != mood:
                conn.execute(f"UPDATE {table} SET audio = ? WHERE id = ?", (json.dumps(new), row["id"]))
    chosen = get_settings(conn)["audio_weather"]
    if audio_id in chosen.values():
        set_setting(conn, "audio_weather", {k: None if v == audio_id else v for k, v in chosen.items()})
    monsters = get_settings(conn)["audio_monsters"]
    if audio_id in monsters.values():
        set_setting(conn, "audio_monsters", {k: v for k, v in monsters.items() if v != audio_id})
    for row in conn.execute("SELECT id, areas FROM scenes WHERE areas LIKE '%\"sound\"%'").fetchall():
        areas = json.loads(row["areas"])
        if any(a.get("sound") == audio_id for a in areas):
            areas = [{**a, "sound": None} if a.get("sound") == audio_id else a for a in areas]
            conn.execute("UPDATE scenes SET areas = ? WHERE id = ?", (json.dumps(areas), row["id"]))


async def _thunder() -> None:
    with get_conn() as conn:
        item = _audio_items(conn, [get_settings(conn)["audio_weather"].get("thunder")])
    if item:
        await live.push_audio(effect=audio.effect(next(iter(item.values()))))


async def _play_mood(scene_id: int) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT audio FROM scenes WHERE id = ?", (scene_id,)).fetchone()
        music, ambience = _mood_items(conn, json.loads(row["audio"] or "{}") if row else {})
    if not music and not ambience:
        raise HTTPException(409, _t("Diese Szene hat keine Stimmung. Unter 🔊 Audio Musik oder Atmosphäre wählen."))
    audio.mood(music, ambience)
    await live.push_audio()
    return {"ok": True, "music": music["name"] if music else None, "ambience": [a["name"] for a in ambience]}


@app.patch("/api/scenes/{scene_id}/audio")
async def patch_scene_audio(scene_id: int, body: SceneAudio):
    """The scene's mood: music, ambience, and whether it starts when the scene comes up on the beamer."""
    with get_conn() as conn:
        _scene_or_404(conn, scene_id)
        row = conn.execute("SELECT audio FROM scenes WHERE id = ?", (scene_id,)).fetchone()
        mood = {"music": None, "ambience": [], "auto": False, **json.loads(row["audio"] or "{}")}
        fields = body.model_dump(exclude_unset=True)
        known = _audio_items(conn, [fields.get("music"), *(fields.get("ambience") or [])])
        if fields.get("music") is not None and fields["music"] not in known:
            raise HTTPException(404, "audio not found")
        if "ambience" in fields:
            fields["ambience"] = list(dict.fromkeys(i for i in (fields["ambience"] or []) if i in known))
        mood.update(fields)
        mood["auto"] = bool(mood.get("auto"))
        conn.execute("UPDATE scenes SET audio = ? WHERE id = ?", (json.dumps(mood), scene_id))
    await live.notify(scene_id=scene_id)
    return mood


class DuckPatch(BaseModel):
    duck: float = Field(ge=0, le=1)


class MonsterSound(BaseModel):
    name: str = Field(min_length=1)
    audio_id: Optional[int] = None


@app.patch("/api/audio-duck")
async def patch_audio_duck(body: DuckPatch):
    """How far music and ambience go down while an effect plays (1: not at all)."""
    with get_conn() as conn:
        set_setting(conn, "audio_duck", round(body.duck, 2))
    await live.notify(settings=True)
    await live.push_audio()
    return {"duck": round(body.duck, 2)}


@app.patch("/api/audio-monsters")
async def patch_audio_monsters(body: MonsterSound):
    """A monster's sound when its turn comes, for every monster of that name (whatever its number)."""
    key = audio.monster_key(body.name)
    if not key:
        raise HTTPException(422, "name")
    with get_conn() as conn:
        if body.audio_id is not None and not _audio_items(conn, [body.audio_id]):
            raise HTTPException(404, "audio not found")
        monsters = dict(get_settings(conn)["audio_monsters"])
        if body.audio_id is None:
            monsters.pop(key, None)
        else:
            monsters[key] = body.audio_id
        set_setting(conn, "audio_monsters", monsters)
    await live.notify(settings=True)
    return monsters


class MoodPatch(BaseModel):
    # Left out: stays; null: none.
    music: Optional[int] = None
    ambience: Optional[list[int]] = None


def _save_mood(conn, table: str, row_id: int, body: MoodPatch) -> dict:
    """A place's or a fight's mood: {music, ambience}, only sounds that exist."""
    row = conn.execute(f"SELECT audio FROM {table} WHERE id = ?", (row_id,)).fetchone()
    mood = {"music": None, "ambience": [], **json.loads(row["audio"] or "{}")}
    mood.pop("auto", None)
    fields = body.model_dump(exclude_unset=True)
    known = _audio_items(conn, [fields.get("music"), *(fields.get("ambience") or [])])
    if fields.get("music") is not None and fields["music"] not in known:
        raise HTTPException(404, "audio not found")
    if "ambience" in fields:
        fields["ambience"] = list(dict.fromkeys(i for i in (fields["ambience"] or []) if i in known))
    mood.update(fields)
    conn.execute(f"UPDATE {table} SET audio = ? WHERE id = ?", (json.dumps(mood), row_id))
    return mood


# Places and chapters of the open campaign: a mood each; one without takes that of the place it lies in.
MOOD_TYPES = ("place", "location")


def _place_row(conn, entry_id: int):
    row = conn.execute(
        f"SELECT id, name, parent_id, audio FROM entries WHERE id = ? AND campaign_id IS ? "
        f"AND type IN ({','.join('?' * len(MOOD_TYPES))})", (entry_id, current_campaign(conn), *MOOD_TYPES)).fetchone()
    if row is None:
        raise HTTPException(404, "place not found")
    return row


def _has_mood(mood: dict) -> bool:
    return bool(mood.get("music") or mood.get("ambience"))


def place_mood(conn, entry_id: int) -> tuple[dict, dict | None]:
    """(the place's own mood, the place it takes one from: {id, name, music, ambience} or None)."""
    row = conn.execute("SELECT id, name, parent_id, audio FROM entries WHERE id = ?", (entry_id,)).fetchone()
    own = {"music": None, "ambience": [], **json.loads(row["audio"] or "{}")} if row else {"music": None, "ambience": []}
    own.pop("auto", None)
    seen = {entry_id}
    while row is not None:
        mood = json.loads(row["audio"] or "{}")
        if _has_mood(mood):
            return own, {"id": row["id"], "name": row["name"], "music": mood.get("music"),
                         "ambience": mood.get("ambience") or []}
        if row["parent_id"] is None or row["parent_id"] in seen:
            break
        seen.add(row["parent_id"])
        row = conn.execute("SELECT id, name, parent_id, audio FROM entries WHERE id = ?", (row["parent_id"],)).fetchone()
    return own, None


async def _play_place(entry_id: int) -> dict:
    with get_conn() as conn:
        _place_row(conn, entry_id)
        _, source = place_mood(conn, entry_id)
        music, ambience = _mood_items(conn, source or {})
    if not music and not ambience:
        raise HTTPException(409, _t("Dieser Ort hat keine Stimmung, auch nicht von dem Ort, in dem er liegt."))
    audio.mood(music, ambience)
    await live.push_audio()
    return {"ok": True, "from": source["name"], "music": music["name"] if music else None,
            "ambience": [a["name"] for a in ambience]}


@app.patch("/api/lookup-story/{entry_id}/audio")
def patch_place_audio(entry_id: int, body: MoodPatch):
    with get_conn() as conn:
        _place_row(conn, entry_id)
        _save_mood(conn, "entries", entry_id, body)
        own, source = place_mood(conn, entry_id)
    return {"audio": own, "audio_from": source}


@app.post("/api/lookup-story/{entry_id}/mood")
async def play_place_mood(entry_id: int):
    return await _play_place(entry_id)


# The fight shown in the tracker: its music, started with the encounter (tracker_start), on top of the rest.

def _fight_mood(conn, encounter_id: int) -> dict:
    row = conn.execute("SELECT audio FROM encounters WHERE id = ?", (encounter_id,)).fetchone()
    mood = {"music": None, "ambience": [], **json.loads(row["audio"] or "{}")} if row else {"music": None, "ambience": []}
    mood.pop("auto", None)
    return mood


async def _start_fight(encounter_id: int, quiet: bool = False) -> dict:
    """quiet: a fight without music is no error (Encounter starten)."""
    with get_conn() as conn:
        music, ambience = _mood_items(conn, _fight_mood(conn, encounter_id))
    if not music and not ambience:
        if quiet:
            return {"ok": True, "music": None}
        raise HTTPException(409, _t("Dieser Encounter hat keine Kampfmusik. Unter Tracker → Kampfmusik wählen."))
    if audio.combat_start(encounter_id, music, ambience):
        await live.push_audio()
    return {"ok": True, "music": music["name"] if music else None, "ambience": [a["name"] for a in ambience]}


async def _end_fight() -> dict:
    if audio.combat_end():
        await live.push_audio()
    return {"ok": True}


@app.get("/api/tracker/audio")
def tracker_audio():
    """The fight music of the encounter on the display."""
    encounter_id = tracker.state.get("encounter_id")
    if encounter_id is None:
        return {"encounter_id": None, "audio": None}
    with get_conn() as conn:
        return {"encounter_id": encounter_id, "audio": _fight_mood(conn, encounter_id)}


@app.patch("/api/tracker/audio")
async def patch_tracker_audio(body: MoodPatch):
    encounter_id = _tracker_encounter_id()
    with get_conn() as conn:
        mood = _save_mood(conn, "encounters", encounter_id, body)
    await live.notify_tracker()
    return {"encounter_id": encounter_id, "audio": mood}


@app.post("/api/tracker/audio/start")
async def tracker_audio_start():
    return await _start_fight(_tracker_encounter_id())


@app.post("/api/tracker/audio/end")
async def tracker_audio_end():
    return await _end_fight()


@app.post("/api/scenes/{scene_id}/mood")
async def play_scene_mood(scene_id: int):
    """Put up the scene's mood now."""
    with get_conn() as conn:
        _scene_or_404(conn, scene_id)
    return await _play_mood(scene_id)


@app.patch("/api/audio-weather")
async def patch_audio_weather(body: AudioWeather):
    """Which sounds go with rain, wind and lightning."""
    with get_conn() as conn:
        fields = body.model_dump(exclude_unset=True)
        known = _audio_items(conn, fields.values())
        for value in fields.values():
            if value is not None and value not in known:
                raise HTTPException(404, "audio not found")
        chosen = {**get_settings(conn)["audio_weather"], **fields}
        set_setting(conn, "audio_weather", chosen)
        sound = _scene_audio(conn)
    await live.notify(settings=True)
    if sound:
        await live.push_audio()
    return chosen


# ---------- table setup ----------

@app.get("/api/settings")
def read_settings():
    with get_conn() as conn:
        return get_settings(conn)


@app.patch("/api/settings")
async def patch_settings(body: SettingsPatch):
    fields = body.model_dump(exclude_unset=True)
    with get_conn() as conn:
        if fields.pop("reset_keystone", False):
            set_setting(conn, "keystone", None)
        if "rotation" in fields:
            fields["rotation"] = fields["rotation"] % 360
        if fields.get("active_beamer_image_id") is not None:
            if conn.execute(
                "SELECT 1 FROM beamer_images WHERE id = ?", (fields["active_beamer_image_id"],)
            ).fetchone() is None:
                raise HTTPException(404, "image not found")
        followed = None
        if fields.get("active_scene_id") is not None:
            if _follow_floor_view(conn, get_settings(conn)["active_scene_id"], fields["active_scene_id"]):
                followed = fields["active_scene_id"]
        for key, value in fields.items():
            set_setting(conn, key, value)
        sound = _scene_audio(conn)
    await live.notify(scene_id=followed, settings=True)
    if sound:
        await live.push_audio()
    return {"ok": True}


@app.get("/api/tracker")
def tracker_state():
    return tracker.state


class TrackerCombatantPatch(BaseModel):
    current_hp: Optional[int] = None
    hp_delta: Optional[int] = None
    temp_hp_delta: Optional[int] = None
    initiative: Optional[int] = None
    status_effects: Optional[list[str]] = None
    is_hidden: Optional[bool] = None
    is_boss: Optional[bool] = None


def _combat():
    from ..combat import main as combat  # late: the tracker part is loaded next to this one
    return combat


# The tracker's remote actions work on its displayed encounter and make its own DM view follow.
TRACKER_TURN_ACTIONS = {"next": "remote_next_turn", "prev": "remote_prev_turn",
                        "roll-initiative": "remote_roll_monster_initiative"}


def _tracker_encounter_id() -> int:
    encounter_id = tracker.state.get("encounter_id")
    if encounter_id is None:
        raise HTTPException(409, "Im Tracker ist kein Encounter in der Anzeige.")
    return encounter_id


@app.post("/api/tracker/turn/{action}")
async def tracker_turn(action: str):
    if action not in TRACKER_TURN_ACTIONS:
        raise HTTPException(404, "unknown action")
    return await tracker.act(getattr(_combat(), TRACKER_TURN_ACTIONS[action]))


@app.get("/api/spells")
async def search_spells(q: str):
    """Spells from the Kampagnenbuch's library whose name contains q, each with the area read from its text."""
    return await spells.search(q)


@app.get("/api/tracker/encounters")
def tracker_encounters():
    return tracker.encounters()


class TrackerEncounterIn(BaseModel):
    encounter_id: int


@app.put("/api/tracker/encounter")
async def tracker_show_encounter(body: TrackerEncounterIn):
    """Switch the tracker's displayed encounter; its DM view follows. Tokens are not touched."""
    return await tracker.act(_combat().remote_show_encounter, body.encounter_id)


@app.post("/api/tracker/reset")
async def tracker_reset():
    return await tracker.act(_combat().reset_encounter, _tracker_encounter_id())


@app.post("/api/tracker/start")
async def tracker_start():
    """Start the shown encounter: monsters at full HP without conditions, the first in the order begins.
    Its fight music (if it has some) starts too."""
    encounter_id = _tracker_encounter_id()
    result = await tracker.act(_combat().start_encounter, encounter_id)
    await _start_fight(encounter_id, quiet=True)
    return result


@app.get("/api/tracker/combatants/{combatant_id}")
async def tracker_combatant(combatant_id: int):
    """One combatant of the shown encounter with its stat block, for the stats window."""
    enc = tracker.encounter(_tracker_encounter_id())
    c = next((c for c in enc["combatants"] if c["id"] == combatant_id), None)
    if c is None:
        raise HTTPException(404, "combatant not found")
    c["spells"] = await _combatant_spells(c)
    return c


async def _combatant_spells(c: dict) -> list[dict]:
    """The spells in the monster's spell lists with their library entries, for hovering in the stats window.
    A monster from the bestiary brings its English original along (translated stat blocks have German names)."""
    if c.get("kind") != "monster" or not c.get("stat_block"):
        return []
    library = await spells.library()
    stat_block_en = None
    if c.get("source") == "custom" and c.get("ref_id"):
        try:
            stat_block_en = kb.custom_monster(c["ref_id"]).get("stat_block_en")
        except HTTPException:  # deleted from the bestiary since
            pass
    return monster_spells.find(c["stat_block"], stat_block_en, library)


@app.patch("/api/tracker/combatants/{combatant_id}")
async def tracker_patch_combatant(combatant_id: int, body: TrackerCombatantPatch):
    combat = _combat()
    fields = combat.CombatantPatch(**body.model_dump(exclude_none=True))
    return await tracker.act(combat.patch_combatant, _tracker_encounter_id(), combatant_id, fields)


# ---------- remote control (Elgato Stream Deck webhooks) ----------
# Same convention as the combat tracker: plain HTTP, every action accepts GET and POST,
# and all actions work on the scene currently shown on the beamer.

def _active_scene(conn) -> dict:
    scene_id = get_settings(conn)["active_scene_id"]
    scene = live.scene_detail(conn, scene_id) if scene_id is not None else None
    if scene is None:
        raise HTTPException(409, "Keine Szene auf dem Beamer. In der DM-Ansicht eine Szene anzeigen.")
    return scene


def _set_view(conn, scene: dict, x: float, y: float, zoom: Optional[float] = None) -> None:
    x = min(max(x, 0), scene["map_w"])
    y = min(max(y, 0), scene["map_h"])
    zoom = scene["view_zoom"] if zoom is None else min(8.0, max(0.05, zoom))
    conn.execute("UPDATE scenes SET view_x = ?, view_y = ?, view_zoom = ? WHERE id = ?", (x, y, zoom, scene["id"]))


async def _remote_done(**extra) -> dict:
    with get_conn() as conn:
        sound = _scene_audio(conn)
        settings = get_settings(conn)
        scene_id = settings["active_scene_id"]
        name = None
        if scene_id is not None:
            row = conn.execute("SELECT name FROM scenes WHERE id = ?", (scene_id,)).fetchone()
            name = row["name"] if row else None
    await live.notify(scene_id=scene_id, settings=True)
    if sound:
        await live.push_audio()
    return {"ok": True, "scene": name, "blackout": settings["blackout"], **extra}


@app.api_route("/api/remote/lightning", methods=["GET", "POST"])
async def remote_lightning():
    """A flash of lightning on the beamer, with thunder if one is set (🔊 Audio → Wetter)."""
    await live.flash()
    await _thunder()
    return {"ok": True}


@app.api_route("/api/remote/blackout", methods=["GET", "POST"])
async def remote_blackout():
    with get_conn() as conn:
        set_setting(conn, "blackout", not get_settings(conn)["blackout"])
    return await _remote_done()


@app.api_route("/api/remote/title", methods=["GET", "POST"])
async def remote_title():
    with get_conn() as conn:
        set_setting(conn, "title_screen", not get_settings(conn)["title_screen"])
    return await _remote_done()


@app.api_route("/api/remote/calibrate", methods=["GET", "POST"])
async def remote_calibrate():
    with get_conn() as conn:
        set_setting(conn, "calibrate", not get_settings(conn)["calibrate"])
    return await _remote_done()


@app.api_route("/api/remote/tracker-strip", methods=["GET", "POST"])
async def remote_tracker_strip():
    with get_conn() as conn:
        set_setting(conn, "tracker_strip", not get_settings(conn)["tracker_strip"])
    return await _remote_done()


@app.api_route("/api/remote/scene/{direction}", methods=["GET", "POST"])
async def remote_scene(direction: str):
    if direction not in ("next", "prev"):
        raise HTTPException(404, "direction must be next or prev")
    with get_conn() as conn:
        ids = [s["id"] for s in live.scene_list(conn)]
        if not ids:
            raise HTTPException(409, "Keine Szenen vorhanden.")
        current = get_settings(conn)["active_scene_id"]
        idx = ids.index(current) if current in ids else -1
        idx = (idx + (1 if direction == "next" else -1)) % len(ids)
        _follow_floor_view(conn, current, ids[idx])
        set_setting(conn, "active_scene_id", ids[idx])
    return await _remote_done()


@app.api_route("/api/remote/area/{number}", methods=["GET", "POST"])
async def remote_reveal_area(number: int):
    """Reveal the n-th area (1-based, as numbered in the DM view) of the beamer scene."""
    with get_conn() as conn:
        scene = _active_scene(conn)
        if not 1 <= number <= len(scene["areas"]):
            raise HTTPException(404, f"Bereich {number} gibt es in dieser Szene nicht.")
        area = scene["areas"][number - 1]
        _save_fog(conn, scene["id"], scene["fog_ops"] + [
            {"mode": "reveal", "shape": "poly", "points": area["points"], "radius": 0}])
    done = await _remote_done(area=area["name"])
    await _area_sound(scene["id"], area)
    return done


@app.api_route("/api/remote/fog/undo", methods=["GET", "POST"])
async def remote_fog_undo():
    with get_conn() as conn:
        scene = _active_scene(conn)
        _save_fog(conn, scene["id"], scene["fog_ops"][:-1])
    return await _remote_done()


@app.api_route("/api/remote/fog/toggle", methods=["GET", "POST"])
async def remote_fog_toggle():
    with get_conn() as conn:
        scene = _active_scene(conn)
        conn.execute("UPDATE scenes SET fog_enabled = ? WHERE id = ?", (0 if scene["fog_enabled"] else 1, scene["id"]))
    return await _remote_done()


@app.api_route("/api/remote/vision/toggle", methods=["GET", "POST"])
async def remote_vision_toggle():
    with get_conn() as conn:
        scene = _active_scene(conn)
        conn.execute("UPDATE scenes SET vision_enabled = ? WHERE id = ?",
                     (0 if scene["vision_enabled"] else 1, scene["id"]))
    await update_vision(scene["id"], force=True)
    return await _remote_done()


@app.api_route("/api/remote/grid/toggle", methods=["GET", "POST"])
async def remote_grid_toggle():
    with get_conn() as conn:
        scene = _active_scene(conn)
        conn.execute("UPDATE scenes SET show_grid = ? WHERE id = ?", (0 if scene["show_grid"] else 1, scene["id"]))
    return await _remote_done()


@app.api_route("/api/remote/move/{direction}", methods=["GET", "POST"])
async def remote_move(direction: str, cells: float = 5):
    """Pan the beamer view. Directions are as seen on the table, whatever the rotation."""
    screen = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}.get(direction)
    if screen is None:
        raise HTTPException(404, "direction must be up, down, left or right")
    with get_conn() as conn:
        scene = _active_scene(conn)
        rot = math.radians(get_settings(conn)["rotation"])
        # The player view draws the map rotated by +rot, so undo that to get map axes.
        dx = screen[0] * math.cos(rot) + screen[1] * math.sin(rot)
        dy = -screen[0] * math.sin(rot) + screen[1] * math.cos(rot)
        step = cells * scene["grid_size"]
        _set_view(conn, scene, scene["view_x"] + dx * step, scene["view_y"] + dy * step)
    return await _remote_done()


@app.api_route("/api/remote/zoom/{direction}", methods=["GET", "POST"])
async def remote_zoom(direction: str):
    factors = {"in": 1.25, "out": 0.8}
    with get_conn() as conn:
        scene = _active_scene(conn)
        if direction == "reset":
            zoom = 1.0
        elif direction in factors:
            zoom = scene["view_zoom"] * factors[direction]
        else:
            raise HTTPException(404, "direction must be in, out or reset")
        _set_view(conn, scene, scene["view_x"], scene["view_y"], zoom)
    return await _remote_done()


@app.api_route("/api/remote/center-current", methods=["GET", "POST"])
async def remote_center_current():
    """Centre the beamer on the token of whoever has the turn in the combat tracker."""
    current = tracker.state["current_combatant_id"]
    with get_conn() as conn:
        scene = _active_scene(conn)
        token = next((t for t in scene["tokens"] if current is not None and t["combatant_id"] == current), None)
        if token is None:
            raise HTTPException(409, _t("Kein Token für den aktiven Kämpfer in dieser Szene."))
        _set_view(conn, scene, token["x"], token["y"])
    return await _remote_done(current=token["name"])


@app.api_route("/api/remote/turn/{direction}", methods=["GET", "POST"])
async def remote_turn(direction: str):
    """Next or previous turn in the combat tracker, so one Stream Deck profile covers both tools."""
    if direction not in ("next", "prev"):
        raise HTTPException(404, "unknown direction")
    return await tracker_turn(direction)


# ---------- backup ----------

# One database for the whole Kampagnenbuch now: its backup holds the maps too (⚙ Einrichtung there).

KB_PORT = 8440


@app.get("/api/backup")
def download_backup(request: Request):
    # Inside the Kampagnenbuch (/tracker/, /map/) its own backup; at the old address the one on its port.
    if request.scope.get("root_path"):
        return RedirectResponse("/api/backup")
    return RedirectResponse(f"{request.url.scheme}://{request.url.hostname}:{KB_PORT}/api/backup")


@app.post("/api/backup/restore")
def restore_backup():
    raise HTTPException(409, _t("Szenen und Karten sind jetzt Teil des Kampagnenbuchs: Sicherungen dort einspielen (⚙ Einrichtung im Kampagnenbuch)."))


# ---------- live updates ----------

# Sound (audio.py): ids as listed in the Audio panel, where each sound has its addresses to copy.
@app.api_route("/api/remote/audio/play/{audio_id}", methods=["GET", "POST"])
async def remote_audio_play(audio_id: int):
    return await _audio_play(audio_id)


@app.api_route("/api/remote/audio/stop/{audio_id}", methods=["GET", "POST"])
async def remote_audio_stop(audio_id: int):
    return await _audio_stop(audio_id)


@app.api_route("/api/remote/audio/toggle/{audio_id}", methods=["GET", "POST"])
async def remote_audio_toggle(audio_id: int):
    return await _audio_toggle(audio_id)


@app.api_route("/api/remote/audio/mood/scene", methods=["GET", "POST"])
async def remote_audio_mood():
    """The mood of the scene on the beamer, now."""
    with get_conn() as conn:
        scene_id = _active_scene(conn)["id"]
    return await _play_mood(scene_id)


@app.api_route("/api/remote/audio/mood/place/{entry_id}", methods=["GET", "POST"])
async def remote_audio_place(entry_id: int):
    """The mood of a place (its number: Nachschlagen → Story → the place)."""
    return await _play_place(entry_id)


@app.api_route("/api/remote/audio/combat/start", methods=["GET", "POST"])
async def remote_audio_combat_start():
    """The fight music of the encounter on the display, without starting the encounter."""
    return await _start_fight(_tracker_encounter_id())


@app.api_route("/api/remote/audio/combat/end", methods=["GET", "POST"])
async def remote_audio_combat_end():
    """Fight over: what played before comes back."""
    return await _end_fight()


@app.api_route("/api/remote/audio/stop-all", methods=["GET", "POST"])
async def remote_audio_stop_all():
    return await _audio_stop_all()


@app.api_route("/api/remote/audio/volume/{kind}/{direction}", methods=["GET", "POST"])
async def remote_audio_volume(kind: str, direction: str, step: float = 0.1):
    """One kind of sound louder or quieter, in steps of 10 % unless step says otherwise."""
    if kind not in audio.KINDS:
        raise HTTPException(404, "kind must be music, ambience or effect")
    sign = {"up": 1, "down": -1}.get(direction)
    if sign is None:
        raise HTTPException(404, "direction must be up or down")
    with get_conn() as conn:
        current = get_settings(conn)["audio_levels"].get(kind, 1.0)
        levels = _set_levels(conn, {kind: current + sign * abs(step)})
    await live.push_audio()
    return {"ok": True, kind: levels[kind]}


@app.websocket("/ws")
async def dm_socket(ws: WebSocket):
    await ws.accept()
    live.dm_sockets.add(ws)
    with get_conn() as conn:
        await ws.send_text(json.dumps({"type": "settings", "settings": get_settings(conn)}))
        await ws.send_text(json.dumps({"type": "scenes", "scenes": live.scene_list(conn)}))
        await ws.send_text(json.dumps({"type": "beamer-images", "images": live.beamer_image_list(conn)}))
        await ws.send_text(json.dumps({"type": "audio-files", "files": audio.library(conn)}))
        await ws.send_text(json.dumps({"type": "audio", "audio": audio.state(*_audio_mix(conn))}))
    await ws.send_text(json.dumps({"type": "tracker", "tracker": tracker.state}))
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        live.dm_sockets.discard(ws)


setup_common(app)
app.mount("/", StaticFiles(directory=str(APP_DIR / "static"), html=True), name="static")
