"""Talks to one campaign's Charaktererstellung over its sync interface (its app/sync.py). urllib only, no
new dependency (same choice as charcreator's own app/content.py), and deliberately a thin, swappable
transport: tests redirect it to the Charaktererstellung's own TestClient instead of a real socket (see
tests/test_char_sync_flow.py).
"""
import json
import os
import ssl
import urllib.error
import urllib.request
from typing import Callable, Optional

from . import i18n

TIMEOUT = 3  # seconds; "not reachable blocks nothing" - the caller moves on after this

# A homelab's own CA (a self-signed certificate for the Charaktererstellung's address): point this at a
# bundle file. Unset (the default): the system's usual trust store, like any other HTTPS connection.
_CA_BUNDLE = os.environ.get("SYNC_CA_BUNDLE")
_SSL_CONTEXT = ssl.create_default_context(cafile=_CA_BUNDLE) if _CA_BUNDLE else None


class SyncError(Exception):
    def __init__(self, status: Optional[int], message: str):
        super().__init__(message)
        self.status = status


# (method, url, headers, body) -> (status, response bytes)
Transport = Callable[[str, str, dict, Optional[bytes]], tuple[int, bytes]]


def _urllib_transport(method: str, url: str, headers: dict, body: Optional[bytes]) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CONTEXT) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        raise SyncError(None, str(e)) from e


_transport: Transport = _urllib_transport


def set_transport(fn: Optional[Transport]) -> None:
    """Tests call this with a fake transport; None restores the real one (urllib)."""
    global _transport
    _transport = fn or _urllib_transport


class SyncClient:
    """One campaign's connection to its Charaktererstellung: address, its campaign token, and the key."""

    def __init__(self, base_url: str, campaign_token: str, sync_key: str):
        self.base_url = base_url.rstrip("/")
        self.campaign_token = campaign_token
        self.sync_key = sync_key

    def _raw(self, method: str, path: str, data: Optional[bytes] = None, content_type: Optional[str] = None) -> bytes:
        url = f"{self.base_url}/api/sync/{self.campaign_token}{path}"
        # The texts of the Verlauf come from there: in the language of this page.
        headers = {"X-Sync-Key": self.sync_key, "Cookie": f"{i18n.COOKIE}={i18n.lang()}"}
        if content_type:
            headers["Content-Type"] = content_type
        status, raw = _transport(method, url, headers, data)
        if status >= 400:
            raise SyncError(status, raw.decode(errors="replace") if raw else f"HTTP {status}")
        return raw

    def _call(self, method: str, path: str, body: Optional[dict] = None):
        if body is None:
            raw = self._raw(method, path)
        else:
            raw = self._raw(method, path, json.dumps(body).encode(), "application/json")
        return json.loads(raw) if raw else None

    def heads(self) -> list[dict]:
        """sync_uid -> rev of every character of the campaign there, plus picture checksums and status."""
        return self._call("GET", "/heads")

    def characters(self, uids: list[str]) -> list[dict]:
        """The latest character_revisions row (sync_uid, rev, author, snapshot) per given sync_uid."""
        if not uids:
            return []
        return self._call("GET", f"/characters?uids={','.join(uids)}")

    def revision(self, uid: str, rev: int) -> Optional[dict]:
        """One older version, as characters() gives the newest; None if there is none."""
        return next(iter(self._call("GET", f"/characters?uids={uid}:{rev}")), None)

    def history(self, uid: str) -> list[dict]:
        return self._call("GET", f"/history?uid={uid}")

    def compare(self, uid: str, rev: int) -> list[dict]:
        """What going back from the newest version to this one would change, by area."""
        return self._call("GET", f"/compare?uid={uid}&rev={rev}")

    def snapshot(self, uid: str, label: str, snapshot: dict) -> dict:
        """Keeps this state there under a name; rev/base_rev: the newest version after and before."""
        return self._call("POST", "/snapshot", {"sync_uid": uid, "label": label, "snapshot": snapshot})

    def content(self) -> dict:
        """The content pack loaded there: uploaded_at, source, fingerprint."""
        return self._call("GET", "/content")

    def picture(self, image_hash: str) -> bytes:
        return self._raw("GET", f"/image/{image_hash}")

    def upload_picture(self, data: bytes, ext: str) -> None:
        """Before a push that names its checksum."""
        self._raw("POST", f"/image?filename=bild.{ext}", data, "application/octet-stream")

    def create(self, sync_uid: str, player_name: Optional[str], snapshot: dict) -> dict:
        """Makes a character there that exists only here; returns its rev."""
        return self._call("POST", "/create", {"sync_uid": sync_uid, "player_name": player_name, "snapshot": snapshot})

    def push(self, sync_uid: str, base_rev: int, snapshot: dict) -> dict:
        """Takes over a snapshot there; raises SyncError(409, …) if base_rev is no longer current."""
        return self._call("POST", "/push", {"sync_uid": sync_uid, "base_rev": base_rev, "snapshot": snapshot})
