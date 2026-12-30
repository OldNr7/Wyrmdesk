"""DeepL with the month's characters used up (status 456): the page hears so, nothing breaks."""
import httpx

from app import translate
from app.db import get_conn


def test_used_up_quota_is_reported_not_a_crash(client, monkeypatch):
    with get_conn() as conn:
        conn.execute("INSERT INTO custom_items (name, item_type, desc, notes) VALUES (?, ?, ?, ?)",
                     ("Rope", "Adventuring Gear", "Rope has 2 hit points.", "System Reference Document 5.1"))
    calls = []

    def deepl(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(456, text="Quota exceeded")

    real = httpx.AsyncClient
    monkeypatch.setattr(translate.httpx, "AsyncClient",
                        lambda *a, **kw: real(*a, transport=httpx.MockTransport(deepl), **kw))
    monkeypatch.setattr(translate, "_api_key", lambda: "test:fx")

    r = client.post("/api/translate/run", params={"scope": "standard", "max_chars": 20000})
    assert r.status_code == 200, r.text
    assert r.json()["quota_exceeded"] is True
    # The glossary was asked for first (and refused the same way), then the lines.
    assert calls[0].endswith("/glossaries") and calls[-1].endswith("/translate")
