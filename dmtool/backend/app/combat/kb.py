"""Link to the Kampagnenbuch, which keeps campaigns, player characters, bestiary, items and spells.

Same process and database: characters are read directly (combatant_view), bestiary and Open5e through
the Kampagnenbuch's own functions. Its pages, API and pictures reach the browser under this app's /kb/
(run.py mounts the Kampagnenbuch there).
"""
from fastapi import HTTPException

# Prefix under which the browser reaches the Kampagnenbuch through this app.
PREFIX = "/kb"


def browser_path(path: str | None) -> str | None:
    """A Kampagnenbuch picture path ("/uploads/x.png") as this app serves it."""
    return f"{PREFIX}{path}" if path and path.startswith("/uploads/") else path


def custom_monster(monster_id) -> dict:
    """A bestiary monster as /api/monsters/custom/{id} gives it (404 if there is none)."""
    from .. import library  # late: the Kampagnenbuch's modules import the tracker's
    try:
        monster_id = int(monster_id)
    except (TypeError, ValueError):
        raise HTTPException(404, "custom monster not found")
    return library.read_custom_monster(monster_id)


async def open5e_monster(slug: str) -> dict:
    """A monster from Open5e as /api/monsters/open5e/{slug} gives it (404 if Open5e has none)."""
    from .. import library
    return await library.get_open5e(slug)
