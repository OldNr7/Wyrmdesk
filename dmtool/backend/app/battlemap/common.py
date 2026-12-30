from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from .. import i18n
from ..combat.db import AVATAR_DIR
from ..common import file_in
from ..db import UPLOAD_DIR
from .db import AUDIO_DIR, BEAMER_IMG_DIR, MAP_DIR, TOKEN_DIR

APP_DIR = Path(__file__).parent
TRACKER_SHARED_DIR = APP_DIR.parent / "combat" / "shared_static"


def setup_common(app: FastAPI) -> None:
    """Routes both the DM app and the player display need: images and the shared renderer."""

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        # Code updates should show up without a manual reload; map images are immutable by name.
        response = await call_next(request)
        if not request.url.path.startswith(("/maps/", "/tokens/", "/beamer-images/", "/audio/")):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/tracker/avatars/{name}")
    def tracker_avatar(name: str):
        # Older portraits, uploaded to the tracker itself.
        return file_in(AVATAR_DIR, name)

    @app.get("/kb/uploads/{name}")
    def kb_upload(name: str):
        # Portraits of characters and bestiary monsters, kept by the Kampagnenbuch.
        return file_in(UPLOAD_DIR, name)

    @app.get("/tracker/shared/{name}")
    def tracker_shared(name: str):
        # The tracker's condition list and icons, so both tools show the same statuses.
        return file_in(TRACKER_SHARED_DIR, name)

    # The UI language (UI_LANG), see ../i18n.py.
    i18n.setup(app)

    # The Kampagnenbuch's shared scripts (navigation between the parts), same process.
    app.mount("/kb/shared", StaticFiles(directory=str(APP_DIR.parent / "shared_static")), name="kb-shared")
    app.mount("/maps", StaticFiles(directory=str(MAP_DIR)), name="maps")
    app.mount("/tokens", StaticFiles(directory=str(TOKEN_DIR)), name="tokens")
    app.mount("/beamer-images", StaticFiles(directory=str(BEAMER_IMG_DIR)), name="beamer-images")
    app.mount("/audio", StaticFiles(directory=str(AUDIO_DIR)), name="audio")
    app.mount("/shared", StaticFiles(directory=str(APP_DIR / "shared_static")), name="shared")
