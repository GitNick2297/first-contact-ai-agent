from __future__ import annotations

from types import SimpleNamespace

from app.api import routes
from app.models.schemas import MessageRole


def test_too_long_message_is_rejected_before_any_llm_call(client, sessions, monkeypatch):
    monkeypatch.setenv("MAX_MESSAGE_CHARS", "10")
    called = []
    monkeypatch.setattr(routes, "generate_bot_response", lambda *a, **k: called.append(1))
    session = sessions.create_session()

    resp = client.post("/api/chat/message", json={"session_id": session.id, "message": "x" * 11})

    assert resp.status_code == 413
    assert "zu lang" in resp.json()["detail"]
    assert called == []
    assert sessions.get_conversation_history(session.id) == []


def test_message_limit_per_session(client, sessions, monkeypatch):
    monkeypatch.setenv("MAX_MESSAGES_PER_SESSION", "2")
    session = sessions.create_session()
    for _ in range(2):
        sessions.add_message(session.id, MessageRole.USER, "Hallo")

    resp = client.post("/api/chat/message", json={"session_id": session.id, "message": "Noch eins"})

    assert resp.status_code == 429
    assert "Termin" in resp.json()["detail"]


def test_speak_requires_existing_session(client, sessions, monkeypatch):
    monkeypatch.setattr(routes, "synthesize_speech", lambda text, fmt: b"\x00\x01")

    assert client.post("/api/chat/speak-b64", json={"text": "Hallo"}).status_code == 403
    assert (
        client.post("/api/chat/speak-b64", json={"text": "Hallo", "session_id": "gibtsnicht"}).status_code
        == 403
    )

    session = sessions.create_session()
    ok = client.post("/api/chat/speak-b64", json={"text": "Hallo", "session_id": session.id})
    assert ok.status_code == 200
    assert ok.json()["audio"]
    mp3 = client.post("/api/chat/speak", json={"text": "Hallo", "session_id": session.id})
    assert mp3.status_code == 200


def test_speak_text_length_limit(client, sessions, monkeypatch):
    monkeypatch.setenv("MAX_TTS_CHARS", "5")
    monkeypatch.setattr(routes, "synthesize_speech", lambda text, fmt: b"\x00")
    session = sessions.create_session()

    resp = client.post("/api/chat/speak-b64", json={"text": "zu langer Text", "session_id": session.id})

    assert resp.status_code == 413


def _fake_openai(monkeypatch):
    calls = []

    class _Transcriptions:
        @staticmethod
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(text="Hallo Clara")

    client = SimpleNamespace(audio=SimpleNamespace(transcriptions=_Transcriptions()))
    monkeypatch.setattr(routes, "get_openai_client", lambda: client)
    return calls


def test_transcribe_requires_session_and_size_limit(client, sessions, monkeypatch):
    calls = _fake_openai(monkeypatch)
    audio = {"audio": ("rec.webm", b"0" * 100, "audio/webm")}

    assert client.post("/api/chat/transcribe", files=audio).status_code == 403

    session = sessions.create_session()
    ok = client.post("/api/chat/transcribe", files=audio, data={"session_id": session.id})
    assert ok.status_code == 200
    assert ok.json()["text"] == "Hallo Clara"
    assert calls[0]["language"] == "de"

    monkeypatch.setenv("MAX_AUDIO_BYTES", "50")
    too_big = client.post("/api/chat/transcribe", files=audio, data={"session_id": session.id})
    assert too_big.status_code == 413
    assert len(calls) == 1


def test_oversized_upload_rejected_before_body_is_read(monkeypatch):
    import dotenv
    from fastapi.testclient import TestClient

    # app.main calls load_dotenv() on import – never load the real backend env in tests
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    from app.main import app

    monkeypatch.setenv("MAX_AUDIO_BYTES", "1000")
    client = TestClient(app)  # no context manager → startup hooks (TTS pre-warm) don't run
    resp = client.post(
        "/api/chat/transcribe",
        files={"audio": ("rec.webm", b"0" * 200_000, "audio/webm")},
    )
    assert resp.status_code == 413


def test_oversized_upload_413_carries_cors_headers(monkeypatch):
    import dotenv
    from fastapi.testclient import TestClient

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    from app.main import app

    monkeypatch.setenv("MAX_AUDIO_BYTES", "1000")
    resp = TestClient(app).post(
        "/api/chat/transcribe",
        files={"audio": ("rec.webm", b"0" * 200_000, "audio/webm")},
        headers={"Origin": "http://localhost:3000"},
    )
    assert resp.status_code == 413
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
