from __future__ import annotations

from app.services import ratelimit


def _new_session(client, ip_header: str | None = None):
    headers = {"X-Real-IP": ip_header} if ip_header else {}
    return client.post("/api/chat/new-session", json={"mode": "text"}, headers=headers)


def test_parse_rules():
    assert ratelimit.parse_rules("5/minute,30/day") == [(5, 60.0), (30, 86400.0)]
    assert ratelimit.parse_rules("3/hours") == [(3, 3600.0)]
    assert ratelimit.parse_rules("kaputt,2/second") == [(2, 1.0)]


def test_limit_returns_german_429_with_retry_after(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_NEW_SESSION", "2/minute")

    assert _new_session(client).status_code == 200
    assert _new_session(client).status_code == 200
    blocked = _new_session(client)

    assert blocked.status_code == 429
    assert "Moment" in blocked.json()["detail"]
    assert int(blocked.headers["Retry-After"]) >= 1


def test_routes_are_limited_independently(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_NEW_SESSION", "1/minute")

    assert _new_session(client).status_code == 200
    assert _new_session(client).status_code == 429
    # A different route still works for the same client
    assert client.get("/api/chat/session/unbekannt").status_code == 404


def test_x_real_ip_only_trusted_behind_proxy(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_NEW_SESSION", "1/minute")

    # Without trust, a faked header does not create a fresh identity
    assert _new_session(client, "1.1.1.1").status_code == 200
    assert _new_session(client, "2.2.2.2").status_code == 429

    ratelimit.limiter.reset()
    monkeypatch.setenv("RATE_LIMIT_TRUST_PROXY", "true")
    assert _new_session(client, "1.1.1.1").status_code == 200
    assert _new_session(client, "2.2.2.2").status_code == 200
    assert _new_session(client, "1.1.1.1").status_code == 429


def test_disabled_limiter_never_blocks(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_NEW_SESSION", "1/minute")  # still disabled via conftest
    for _ in range(3):
        assert _new_session(client).status_code == 200
