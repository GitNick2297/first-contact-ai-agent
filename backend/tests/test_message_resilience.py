from __future__ import annotations

from fastapi.testclient import TestClient

from app.agents import flow
from app.api import routes


class _Boom:
    class chat:
        class completions:
            @staticmethod
            def create(**kwargs):
                raise RuntimeError("OpenAI down")


def test_extraction_failure_keeps_existing_data(monkeypatch):
    monkeypatch.setattr(flow, "get_openai_client", lambda: _Boom())

    merged, topic = flow.extract_collected_data("Hallo", "Guten Tag", [], {"name": "Erika"})

    assert merged == {"name": "Erika"}
    assert topic is None


def test_failed_reply_does_not_duplicate_user_message(client, sessions, monkeypatch):
    session = sessions.create_session()

    def broken_reply(*args, **kwargs):
        raise RuntimeError("OpenAI down")

    monkeypatch.setattr(routes, "generate_bot_response", broken_reply)
    client = TestClient(client.app, raise_server_exceptions=False)

    resp = client.post("/api/chat/message", json={"session_id": session.id, "message": "Hallo"})

    assert resp.status_code == 500
    assert sessions.get_conversation_history(session.id) == []
