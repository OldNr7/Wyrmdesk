"""Kampagnenbuch, Combat Tracker and Battlemap in one process.

  port 8000  Spielleiter: Kampagnenbuch at /, Combat Tracker at /tracker/, Battlemap at /map/
  port 8001  Beamer and players: handouts at /, /spieler/, tracker display at /anzeige/tracker/,
             battlemap beamer at /beamer/

The native app (dmtool/desktop) sets GM_HOST, GM_PORT and PUBLIC_LISTEN_PORT: it listens on the published
ports (8440, 8441) directly, the Spielleiter part only on this computer.

Since phase 2 all parts use this database (merge.py moved the old ones in once). They call each other's
functions directly; internal.py only passes on that something changed (a fight wakes the battlemap).
"""
import asyncio
import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Mount, Route, WebSocketRoute

from . import backup, book_import, changes, char_options, char_sync_flow, internal, library, merge, tracker
from .battlemap import db as map_db, live as map_live, tracker as map_tracker
from .battlemap.main import app as map_app
from .battlemap.public import app as map_public_app
from .combat import db as combat_db
from .combat.main import app as combat_app
from .combat.public import app as combat_public_app
from .db import DB_PATH, get_conn, init_db
from .main import BACKUP_DB_NAME, BACKUP_FOLDERS, app as main_app
from .public import app as public_app

# Where the beamer finds the tracker strip and the handouts: the same origin as the beamer page now.
TRACKER_DISPLAY_PATH = "/anzeige/tracker"

# Where the servers listen. The defaults are the container's, compose.yaml publishes them.
GM_HOST = os.environ.get("GM_HOST", "0.0.0.0")
GM_PORT = int(os.environ.get("GM_PORT", "8000"))
PUBLIC_LISTEN_PORT = int(os.environ.get("PUBLIC_LISTEN_PORT", "8001"))


def _slash(prefix: str) -> Route:
    """/tracker -> /tracker/, so the pages' relative paths resolve inside their part."""
    async def redirect(request: Request):
        return RedirectResponse(f"{prefix}/" + (f"?{request.url.query}" if request.url.query else ""))
    return Route(prefix, redirect)


def _picture_mounts() -> list[Mount]:
    """Files the parts store with absolute paths: tracker portraits, battlemap maps and tokens, sounds."""
    return [Mount("/avatars", app=StaticFiles(directory=str(combat_db.AVATAR_DIR))),
            Mount("/maps", app=StaticFiles(directory=str(map_db.MAP_DIR))),
            Mount("/tokens", app=StaticFiles(directory=str(map_db.TOKEN_DIR))),
            Mount("/beamer-images", app=StaticFiles(directory=str(map_db.BEAMER_IMG_DIR))),
            # Sounds for the beamer (battlemap/audio.py); StaticFiles answers range requests, so a beamer can
            # join a piece in the middle.
            Mount("/audio", app=StaticFiles(directory=str(map_db.AUDIO_DIR)))]


def _mount_parts() -> None:
    """The parts in front of the Kampagnenbuch's own routes (its "/" static mount would take everything).
    The root mounts serve picture paths stored in the databases ("/avatars/…", "/kb/uploads/…")."""
    main_app.router.routes[0:0] = [
        WebSocketRoute("/ws/changes", changes.socket),  # changes.py: tells pages to load again
        _slash("/tracker"), Mount("/tracker", app=combat_app),
        _slash("/map"), Mount("/map", app=map_app),
        *_picture_mounts(),
        Mount("/kb", app=main_app),  # what the parts reached as "/kb/…" is the Kampagnenbuch itself
    ]
    # The tracker's pages reach the Kampagnenbuch's API, scripts and pictures under /tracker/kb/ (also at
    # the old tracker port): the Kampagnenbuch itself, mounted there.
    combat_app.router.routes[0:0] = [Mount("/kb", app=main_app)]
    public_app.router.routes[0:0] = [
        WebSocketRoute("/ws/changes", changes.socket),
        _slash(TRACKER_DISPLAY_PATH), Mount(TRACKER_DISPLAY_PATH, app=combat_public_app),
        _slash("/beamer"), Mount("/beamer", app=map_public_app),
        *_picture_mounts(),
        Mount("/kb", app=main_app),  # the tracker display proxied this to the Kampagnenbuch before
    ]
    # JSON, scripts and styles compressed (the library alone is megabytes of JSON); Starlette leaves
    # pictures, zips and event streams as they are.
    for app in (main_app, public_app):
        app.add_middleware(GZipMiddleware, minimum_size=1024)


def _connect_parts() -> None:
    """The parts call each other's functions directly; here only what follows a change is wired up."""
    map_tracker.TRACKER_DISPLAY_URL = TRACKER_DISPLAY_PATH
    map_tracker.state["display_url"] = TRACKER_DISPLAY_PATH
    map_live.HANDOUT_URL = "/?overlay=1"
    # A change in a fight (or a character's HP): the battlemap looks again now, not in 1.5 s.
    internal.on_change(map_tracker._wake.set)
    # Any write (a sheet saved in the Kampagnenbuch, HP from a player's tablet) as well.
    internal.on_data(map_tracker._wake.set)
    # Another campaign: the battlemap lists its scenes (DM views get the new list right away).
    internal.on_campaign(_list_scenes)
    # A synced character's sheet or play state changed: sync its campaign again soon (char_sync_flow.py).
    internal.on_character_changed(char_sync_flow._on_character_changed)
    # Changes reported from routes in worker threads go to the servers' event loop (internal.py).
    main_app.router.lifespan_context = _bind_loop


def _list_scenes() -> None:
    try:
        asyncio.get_running_loop().create_task(map_live.notify(scenes=True))
    except RuntimeError:  # no event loop running: no WebSocket to tell either
        pass


@asynccontextmanager
async def _bind_loop(app):
    internal.bind(asyncio.get_running_loop())
    yield


async def repair_library() -> None:
    """One-off fixes of imported library entries that need Open5e (see repair_columns)."""
    try:
        fixed = await char_options.repair_columns()
        if fixed:
            print(f"Bibliothek: {fixed} Tabellenspalten von Open5e ergänzt", flush=True)
    except Exception as e:  # no internet, Open5e down …: try again on the next start
        print(f"Bibliothek: Tabellenspalten nicht ergänzt ({e})", flush=True)
    try:
        sized = await library.fill_monster_sizes()
        if sized:
            print(f"Bestiarium: Grösse von {sized} Monstern von Open5e ergänzt", flush=True)
    except Exception as e:
        print(f"Bestiarium: Grössen nicht ergänzt ({e})", flush=True)


async def prune_tracker() -> None:
    """Combatants of characters deleted while the tracker was down."""
    await asyncio.sleep(2)
    tracker.prune_roster()


async def main() -> None:
    init_db()
    combat_db.init_db()
    map_db.init_db()
    merged = merge.run(list(map_db.DEFAULT_SETTINGS))
    with get_conn() as conn:
        moved = book_import.restructure_imported_monsters(conn)
    if moved:
        print(f"Bestiarium: {moved} Monster aus D&D Beyond neu gegliedert", flush=True)
    if merged:
        print(f"Zusammenführung: {merged}", flush=True)
    _mount_parts()
    _connect_parts()
    repair = asyncio.create_task(repair_library())  # noqa: F841 - keeps the task referenced
    prune = asyncio.create_task(prune_tracker())  # noqa: F841
    char_sync_flow.sync_all_configured()
    apps = [(main_app, GM_HOST, GM_PORT), (public_app, "0.0.0.0", PUBLIC_LISTEN_PORT)]
    # One process for all apps, so the WebSocket registries (live.py of each part) are shared.
    servers = [uvicorn.Server(uvicorn.Config(a, host=h, port=p, log_level="info")) for a, h, p in apps]
    await asyncio.gather(
        *(s.serve() for s in servers),
        map_tracker.poll_forever(map_live.notify_tracker),
        backup.auto_backup_forever(DB_PATH, BACKUP_DB_NAME, BACKUP_FOLDERS, "dmtool"),
    )


if __name__ == "__main__":
    asyncio.run(main())
