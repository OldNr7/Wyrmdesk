"""Live state: what each kind of client sees, and pushing it over WebSocket.

Both FastAPI apps (DM and player display) run in the same process and event loop
(see run.py), so one in-memory registry of sockets serves both.
"""
import hashlib
import json
import os
import re
import sqlite3
import time
from pathlib import Path

from fastapi import WebSocket

from . import audio, links, tracker, vision
from .db import current_campaign, get_conn, get_settings, row_to_dict

# The Kampagnenbuch's handout display, laid over the map by the beamer browser itself.
DMTOOL_DISPLAY_URL = os.environ.get("DMTOOL_DISPLAY_URL", "").rstrip("/")
# The handout display laid over the map; run.py sets it to the same origin as the beamer.
HANDOUT_URL = f"{DMTOOL_DISPLAY_URL}/?overlay=1" if DMTOOL_DISPLAY_URL else None

dm_sockets: set[WebSocket] = set()
player_sockets: set[WebSocket] = set()


def _page_build() -> str:
    """A fingerprint of the files the beamer page loads. It changes with an update, so a beamer that stayed
    open through one reloads itself instead of running old code against the new server."""
    app_dir = Path(__file__).parent
    dirs = [app_dir / "player_static", app_dir / "shared_static", app_dir.parent / "combat" / "shared_static",
            app_dir.parent / "shared_static", app_dir.parent / "lang"]
    digest = hashlib.sha256()
    for folder in dirs:
        if not folder.is_dir():
            continue
        for f in sorted(folder.rglob("*")):
            if f.is_file() and f.suffix in (".js", ".css", ".html", ".json"):
                digest.update(str(f.relative_to(folder)).encode())
                digest.update(f.read_bytes())
    return digest.hexdigest()[:16]


PAGE_BUILD = _page_build()


def scene_detail(conn, scene_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM scenes WHERE id = ?", (scene_id,)).fetchone()
    if row is None:
        return None
    scene = row_to_dict(row)
    scene["fog_ops"] = json.loads(scene["fog_ops"])
    scene["areas"] = json.loads(scene["areas"])
    scene["walls"] = json.loads(scene["walls"])
    scene["vision_polys"] = json.loads(scene["vision_polys"])
    scene["templates"] = json.loads(scene["templates"])
    scene["notes"] = json.loads(scene.get("notes") or "[]")
    for key, empty in (("lights", "[]"), ("lighting", "{}"), ("weather", "{}"), ("hidden_objects", "[]"), ("links", "[]"), ("casters", "[]")):
        scene[key] = json.loads(scene.get(key) or empty)
    scene["audio"] = json.loads(scene.get("audio") or "{}")
    scene["grid_import"] = json.loads(scene["grid_import"]) if scene.get("grid_import") else None
    scene["map_url"] = f"/maps/{scene['map_file']}" if scene["map_file"] else None
    scene["fog_base_url"] = f"/maps/{scene['fog_base']}" if scene["fog_base"] else None
    tokens = conn.execute("SELECT * FROM tokens WHERE scene_id = ? ORDER BY id", (scene_id,)).fetchall()
    scene["tokens"] = [row_to_dict(t) for t in tokens]
    # The DM view's light preview: the same as on the beamer.
    scene["light"] = light_payload(conn, scene)
    scene["weather_live"] = weather_payload(scene)
    return scene


def beamer_image_list(conn) -> list[dict]:
    rows = conn.execute("SELECT id, name, file FROM beamer_images ORDER BY sort_order, id").fetchall()
    return [{"id": r["id"], "name": r["name"], "url": f"/beamer-images/{r['file']}"} for r in rows]


def scene_list(conn) -> list[dict]:
    """The scenes of the campaign open in the Kampagnenbuch, and those not assigned to any yet."""
    campaign = current_campaign(conn)
    rows = conn.execute(
        "SELECT id, name, map_file, campaign_id, building, floor_index, floor_name FROM scenes "
        "WHERE ? IS NULL OR campaign_id = ? OR campaign_id IS NULL "
        "ORDER BY (campaign_id IS NULL), sort_order, id", (campaign, campaign)).fetchall()
    return [row_to_dict(r) for r in rows]


# "darkvision 60 ft.", "Dunkelsicht 18 m" in a stat block's senses.
DARKVISION_RE = re.compile(r"(?:darkvision|dunkelsicht)\D{0,6}(\d+(?:[.,]\d+)?)\s*(ft|feet|fuss|fu\u00df|m)?", re.I)


def darkvision_feet(stat_block: str | dict | None) -> int:
    if not stat_block:
        return 0
    sb = json.loads(stat_block) if isinstance(stat_block, str) else stat_block
    m = DARKVISION_RE.search(str((sb or {}).get("senses") or ""))
    if not m:
        return 0
    value = float(m.group(1).replace(",", "."))
    return round(value * 10 / 3) if (m.group(2) or "").lower() == "m" else round(value)


def token_darkvision(conn, token: dict) -> int:
    """Set on the token, else from the character sheet of the party member behind it."""
    if token.get("darkvision") is not None:
        return max(0, int(token["darkvision"]))
    if not token.get("character_id"):
        return 0
    try:
        row = conn.execute("SELECT stat_block FROM characters WHERE id = ?", (token["character_id"],)).fetchone()
    except sqlite3.OperationalError:  # no Kampagnenbuch tables
        return 0
    return darkvision_feet(row["stat_block"]) if row else 0


def light_payload(conn, scene: dict) -> dict | None:
    """Dynamic light for the beamer (shared_static/light.js), for maps from Wyrmforge with light."""
    lighting = scene["lighting"]
    if not lighting or lighting.get("baked"):
        return None
    # Only what stops light; secret doors as plain walls or doors, so nothing gives them away.
    walls = [{"a": w["a"], "b": w["b"], "kind": "door" if w["kind"] == "secret" else w["kind"],
              "open": bool(w.get("open")), "side": w.get("side") or 0} for w in scene["walls"]]
    viewers = []
    for t in scene["tokens"]:
        if t["vision"]:
            dv = token_darkvision(conn, t)
            if dv:
                viewers.append({"id": t["id"], "x": t["x"], "y": t["y"], "range": dv})
    return {
        "lights": [l for l in scene["lights"] if l.get("on", True)],
        "walls": walls,
        "areas": [{"points": a["points"], "indoor": not a.get("outdoor", False), "darkness": a.get("darkness")}
                  for a in scene["areas"] if "outdoor" in a],
        "darkness": lighting.get("darkness", 0), "indoorDarkness": lighting.get("indoorDarkness", 0),
        "tint": lighting.get("tint", "#141a2e"), "viewers": viewers,
        # Objects that throw shadows; they never change after the import, so the scene is their key.
        "casters": scene["casters"], "castersKey": str(scene["id"]),
    }


WEATHER_KEYS = ("fog", "fogColor", "rain", "snow", "windFrom", "wind")


def weather_payload(scene: dict) -> dict | None:
    """Weather on the beamer (shared_static/weather.js): any scene can have it; rooms from Wyrmforge that
    are indoors stay dry and clear."""
    w = scene["weather"]
    if not w or w.get("baked") or not any((w.get(k) or 0) > 0 for k in ("fog", "rain", "snow")):
        return None
    out = {k: w[k] for k in WEATHER_KEYS if k in w}
    # The wind comes from a compass direction; on the map that is turned by where north is (scene.north).
    out["windFrom"] = (out.get("windFrom", 315) + (scene.get("north") or 0)) % 360
    return {
        **out,
        "shelter": [a["points"] for a in scene["areas"] if "outdoor" in a and not a["outdoor"]],
    }


async def flash() -> None:
    """Lightning: a short flash on the beamer (and in the DM view)."""
    await _send_all(player_sockets, {"type": "flash"})
    await _send_all(dm_sockets, {"type": "flash"})


def player_payload(conn) -> dict:
    settings = get_settings(conn)
    image_url = None
    if settings["active_beamer_image_id"] is not None:
        row = conn.execute(
            "SELECT file FROM beamer_images WHERE id = ?", (settings["active_beamer_image_id"],)
        ).fetchone()
        if row:
            image_url = f"/beamer-images/{row['file']}"
    scene = None
    if image_url is None and settings["active_scene_id"] is not None:
        scene = scene_detail(conn, settings["active_scene_id"])
    if scene is not None:
        # Line of sight is active once at least one player token has sight switched on.
        sight = [p["points"] for p in scene["vision_polys"]] if scene["vision_enabled"] else []
        tokens = []
        for t in scene["tokens"]:
            if not t["on_player"] or links.prepared(t):
                continue
            status = tracker.combatant_status(t["combatant_id"])
            # Lurking monsters stay off the table until the DM reveals them in the tracker.
            if status.get("hidden"):
                continue
            # Creatures in explored but currently unseen rooms aren't shown either. A creature is seen as
            # soon as a good part of it is in sight, not only once its centre is.
            if sight and not vision.token_in_sight(t["x"], t["y"], t["size"] * scene["grid_size"] / 2, sight):
                continue
            tokens.append({
                "id": t["id"], "x": t["x"], "y": t["y"], "size": t["size"], "color": t["color"],
                "image": t["image"], "current": status.get("current", False), "dead": status.get("dead", False),
                "boss": status.get("boss", False),
            })
        scene = {
            "id": scene["id"], "map_url": scene["map_url"], "map_w": scene["map_w"], "map_h": scene["map_h"],
            "grid_size": scene["grid_size"], "grid_ox": scene["grid_ox"], "grid_oy": scene["grid_oy"],
            "show_grid": scene["show_grid"], "compass": scene["compass"], "north": scene["north"],
            "fog_enabled": scene["fog_enabled"], "fog_ops": scene["fog_ops"],
            "fog_base_url": scene["fog_base_url"],
            "view_x": scene["view_x"], "view_y": scene["view_y"], "view_zoom": scene["view_zoom"],
            "tokens": tokens, "sight": sight,
            "templates": [t for t in scene["templates"] if t.get("on_player", True)],
            "light": light_payload(conn, scene),
            "weather": weather_payload(scene),
            # Hidden objects the DM revealed: their pictures, drawn on the map (under the fog).
            "revealed": [{"url": f"/maps/{o['image']}", "x": o["x"], "y": o["y"], "w": o["iw"], "h": o["ih"]}
                         for o in scene["hidden_objects"] if o.get("revealed") and o.get("image")],
        }
    return {
        "blackout": settings["blackout"], "calibrate": settings["calibrate"], "ppi": settings["ppi"],
        "rotation": settings["rotation"], "keystone": settings["keystone"], "scene": scene,
        "fog_color": settings["fog_color"], "compass_corner": settings["compass_corner"],
        "image_url": image_url,
        # The custom image replaces the battlemap and its tracker strip, not just the map.
        "tracker_strip_url": tracker.TRACKER_DISPLAY_URL if settings["tracker_strip"] and not image_url else None,
        "tracker_strip_px": settings["tracker_strip_px"],
        "title": settings["title_screen"],
        "handout_url": HANDOUT_URL if HANDOUT_URL and settings["handout_overlay"] else None,
        "lookup": settings["lookup"],
        "lookup_scale": settings["lookup_scale"],
        # Sound goes on whatever the picture does (blackout, title screen, another scene), see audio.py.
        "audio": audio.state(settings["audio_levels"], settings["audio_duck"]),
    }


async def _send_all(sockets: set[WebSocket], message: dict) -> None:
    text = json.dumps(message)
    for ws in list(sockets):
        try:
            await ws.send_text(text)
        except Exception:
            sockets.discard(ws)


async def push_player() -> None:
    with get_conn() as conn:
        payload = player_payload(conn)
    await _send_all(player_sockets, {"type": "state", "state": payload})


async def notify(scene_id: int | None = None, settings: bool = False, scenes: bool = False,
                  images: bool = False) -> None:
    """Tell DM views what changed and refresh the player display."""
    with get_conn() as conn:
        if scenes:
            await _send_all(dm_sockets, {"type": "scenes", "scenes": scene_list(conn)})
        if images:
            await _send_all(dm_sockets, {"type": "beamer-images", "images": beamer_image_list(conn)})
        if settings:
            await _send_all(dm_sockets, {"type": "settings", "settings": get_settings(conn)})
        if scene_id is not None:
            scene = scene_detail(conn, scene_id)
            if scene is not None:
                await _send_all(dm_sockets, {"type": "scene", "scene": scene})
    await push_player()


def audio_mix(conn) -> tuple[dict, float]:
    """The levels of the three kinds and how far music and ambience go down under an effect."""
    settings = get_settings(conn)
    return settings["audio_levels"], settings["audio_duck"]


async def push_audio(effect: dict | None = None, files: bool = False) -> None:
    """What plays on the beamer (and the DM's soundboard); an effect is sent once, to be played right away.
    files: the library changed too (DM views list it)."""
    with get_conn() as conn:
        state = audio.state(*audio_mix(conn))
        library = audio.library(conn) if files else None
    message = {"type": "audio", "audio": state}
    await _send_all(player_sockets, message)
    if library is not None:
        await _send_all(dm_sockets, {"type": "audio-files", "files": library})
    await _send_all(dm_sockets, message)
    if effect is not None:
        message = {"type": "audio-effect", "effect": effect, "now": time.time()}
        await _send_all(player_sockets, message)
        await _send_all(dm_sockets, message)


def _turn_sound() -> dict | None:
    current = next((c for c in tracker.state.get("combatants") or []
                    if c["id"] == tracker.state.get("current_combatant_id")), None)
    if current is None or current["kind"] != "monster" or current.get("is_hidden"):
        return None
    with get_conn() as conn:
        audio_id = get_settings(conn)["audio_monsters"].get(audio.monster_key(current["name"]))
        row = conn.execute("SELECT * FROM audio_files WHERE id = ?", (audio_id,)).fetchone() if audio_id else None
    return audio.effect(audio.entry(row)) if row else None


async def notify_tracker() -> None:
    # Another encounter shown: the party's tokens go with it (links.py).
    with get_conn() as conn:
        changed = links.follow_encounter(conn)
        scenes = [s for s in (scene_detail(conn, sid) for sid in changed) if s is not None]
    await _send_all(dm_sockets, {"type": "tracker", "tracker": tracker.state})
    for scene in scenes:
        await _send_all(dm_sockets, {"type": "scene", "scene": scene})
    await push_player()
    # A monster's turn: its sound, once (not for one still lurking, that would give it away).
    if tracker.state.get("ok") and audio.turn(tracker.state.get("encounter_id"), tracker.state.get("current_combatant_id")):
        effect = _turn_sound()
        if effect is not None:
            await push_audio(effect=effect)
    # The fight with music left the display (cleared, or another encounter): what played before comes back.
    if audio.combat_id() is not None and tracker.state.get("ok") and tracker.state.get("encounter_id") != audio.combat_id():
        if audio.combat_end():
            await push_audio()
