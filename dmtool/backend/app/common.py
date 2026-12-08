from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import UPLOAD_DIR
from . import i18n

APP_DIR = Path(__file__).parent


def file_in(directory: Path, name: str) -> FileResponse:
    """A file of one part served by another (portraits, the tracker's scripts): a plain name inside
    directory, never a path that climbs out of it."""
    if not name or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(400, "invalid name")
    path = directory / name
    if not path.is_file():
        raise HTTPException(404, "file not found")
    return FileResponse(path)


def setup_common(app: FastAPI) -> None:
    """Routes both the DM app and the handout display need: images and shared scripts."""

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        # Code updates should show up without a manual reload; uploads are immutable by name.
        response = await call_next(request)
        if not request.url.path.startswith("/uploads/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/tracker/avatars/{name}")
    def tracker_avatar(name: str):
        # Older portraits, uploaded to the tracker itself.
        from .combat.db import AVATAR_DIR
        return file_in(AVATAR_DIR, name)

    # The UI language (UI_LANG): its texts and i18n.js, loaded by every page first (see i18n.py).
    i18n.setup(app)

    app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
    app.mount("/shared", StaticFiles(directory=str(APP_DIR / "shared_static")), name="shared")
