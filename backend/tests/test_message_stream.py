from __future__ import annotations

import json
from types import SimpleNamespace

from app.agents import flow
from app.api import routes


def _events(resp) -> list[dict]:
    return [json.loads(line) for line in resp.text.splitlines() if line.strip()]


def _fake_stream_reply(text_parts: list[str], booking: dict | None = None):
    def fake(user_message, history, existing_data, on_delta):
        for part in text_parts:
            on_delta(part)
        return flow.BotTurn(text="".join(text_parts), booking=booking)

    return fake


def _fake_tts(calls: list[str], fail_on: str | None = None):
    async def fake(text, tts_format):
        calls.append(text)
        if fail_on and fail_on in text:
            return None
        return f"AUDIO[{text}]" if tts_format else None

    return fake


def test_stream_sends_sentences_in_order_then_done(client, sessions, monkeypatch):
    session = sessions.create_session()
    tts_calls: list[str] = []
    monkeypatch.setattr(
        routes,
        "stream_bot_response",
        _fake_stream_reply(
            ["Schön, Frau Muster", "mann! Wie groß ist Ihre ", "Küche ungefähr? ", "Und welche Form hat sie?"]
        ),
    )
    monkeypatch.setattr(routes, "_synthesize_or_none", _fake_tts(tts_calls))
    monkeypatch.setattr(
        routes,
        "extract_collected_data",
        lambda *a: ({"name": "Erika Mustermann"}, "space_info"),
    )

    resp = client.post(
        "/api/chat/message-stream",
        json={"session_id": session.id, "message": "Ich bin Erika", "tts_format": "pcm"},
    )

    assert resp.status_code == 200
    events = _events(resp)
    sentences = [e for e in events if e["type"] == "sentence"]
    assert [s["text"] for s in sentences] == [
        "Schön, Frau Mustermann! Wie groß ist Ihre Küche ungefähr?",
        "Und welche Form hat sie?",
    ]
    assert all(s["audio_b64"].startswith("AUDIO[") for s in sentences)
    done = events[-1]
    assert done["type"] == "done"
    assert done["response"] == "Schön, Frau Mustermann! Wie groß ist Ihre Küche ungefähr? Und welche Form hat sie?"
    assert done["collected_data"]["name"] == "Erika Mustermann"
    assert done["audio_b64"] is None
    assert {"progress", "guided_inputs", "phase"} <= done.keys()

    history = sessions.get_conversation_history(session.id)
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[-1]["content"] == done["response"]


def test_stream_tts_failure_still_delivers_text(client, sessions, monkeypatch):
    session = sessions.create_session()
    monkeypatch.setattr(
        routes,
        "stream_bot_response",
        _fake_stream_reply(["Danke für die Info zur Küche. ", "Welcher Stil gefällt Ihnen am besten?"]),
    )
    monkeypatch.setattr(routes, "_synthesize_or_none", _fake_tts([], fail_on="Stil"))
    monkeypatch.setattr(routes, "extract_collected_data", lambda *a: ({}, None))

    resp = client.post(
        "/api/chat/message-stream",
        json={"session_id": session.id, "message": "L-Form", "tts_format": "pcm"},
    )

    sentences = [e for e in _events(resp) if e["type"] == "sentence"]
    assert len(sentences) == 2
    assert sentences[0]["audio_b64"]
    assert sentences[1]["audio_b64"] is None
    assert _events(resp)[-1]["type"] == "done"


def test_stream_agent_booking_reaches_done(client, sessions, monkeypatch):
    session = sessions.create_session()
    booking = {
        "uid": "bk_1",
        "start": "2026-12-01T09:00:00.000Z",
        "end": "2026-12-01T10:00:00.000Z",
        "attendees": [{"email": "erika@example.com"}],
    }
    monkeypatch.setattr(
        routes,
        "stream_bot_response",
        _fake_stream_reply(["Ihr Termin ist gebucht, bis bald im Studio!"], booking=booking),
    )
    monkeypatch.setattr(routes, "_synthesize_or_none", _fake_tts([]))
    monkeypatch.setattr(
        routes, "extract_collected_data", lambda *a: ({"contact_email": "erika@example.com"}, None)
    )

    resp = client.post(
        "/api/chat/message-stream",
        json={"session_id": session.id, "message": "Den ersten bitte", "tts_format": "pcm"},
    )

    done = _events(resp)[-1]
    assert done["type"] == "done"
    assert done["collected_data"]["booking"]["uid"] == "bk_1"
    assert done["phase"] == "review"
    assert sessions.get_session(session.id).collected_data.booking.uid == "bk_1"


def test_stream_reply_failure_sends_error_and_drops_user_turn(client, sessions, monkeypatch):
    session = sessions.create_session()

    def broken(*args, **kwargs):
        raise RuntimeError("OpenAI down")

    monkeypatch.setattr(routes, "stream_bot_response", broken)

    resp = client.post(
        "/api/chat/message-stream",
        json={"session_id": session.id, "message": "Hallo", "tts_format": "pcm"},
    )

    events = _events(resp)
    assert events == [{"type": "error", "status": 500, "detail": routes.texts.ERR_REPLY_FAILED}]
    assert sessions.get_conversation_history(session.id) == []


def test_stream_unknown_session_is_plain_404(client):
    resp = client.post(
        "/api/chat/message-stream", json={"session_id": "nope", "message": "Hallo"}
    )
    assert resp.status_code == 404


def test_flow_stream_bot_response_forwards_deltas(monkeypatch):
    def chunk(text):
        return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text))])

    created: dict = {}

    class FakeClient:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    created.update(kwargs)
                    return iter([chunk("Hallo "), SimpleNamespace(choices=[]), chunk(None), chunk("Erika!")])

    monkeypatch.setattr(flow, "get_openai_client", lambda: FakeClient())
    received: list[str] = []

    turn = flow.stream_bot_response("Hi", [], {"name": "Erika"}, received.append)

    assert received == ["Hallo ", "Erika!"]
    assert turn.text == "Hallo Erika!"
    assert created["stream"] is True
    assert "tools" not in created


def test_flow_stream_calendar_stage_uses_tool_path(monkeypatch):
    monkeypatch.setattr(
        flow,
        "generate_bot_response",
        lambda *a: flow.BotTurn(text="Gebucht!", booking={"uid": "x"}),
    )
    data = {
        "name": "Erika",
        "space_info": "12 qm",
        "style_preference": "modern",
        "special_wishes": "Insel",
        "budget": "20000",
    }
    received: list[str] = []

    turn = flow.stream_bot_response("Den ersten", [], data, received.append)

    assert received == ["Gebucht!"]
    assert turn.booking == {"uid": "x"}


def test_split_sentences_keeps_times_prices_and_abbreviations():
    text = (
        "Ihr Termin ist am 3. Juni um 14.30 Uhr. "
        "Das Budget liegt bei ca. 3.000 €, z. B. für Geräte. "
        "Passt das so für Sie?"
    )
    assert flow.split_sentences(text) == [
        "Ihr Termin ist am 3. Juni um 14.30 Uhr.",
        "Das Budget liegt bei ca. 3.000 €, z. B. für Geräte.",
        "Passt das so für Sie?",
    ]


def test_split_sentences_merges_short_pieces():
    assert flow.split_sentences("Super! Danke. Wie groß ist die Küche?") == [
        "Super! Danke. Wie groß ist die Küche?"
    ]


def test_chunker_waits_for_whitespace_before_cutting():
    chunker = flow.SentenceChunker()
    assert chunker.feed("Das kostet ungefähr 3.") == []
    assert chunker.feed("000 Euro insgesamt. Noch") == ["Das kostet ungefähr 3.000 Euro insgesamt."]
    assert chunker.flush() == ["Noch"]


def test_stream_disconnect_still_commits_agent_booking(sessions, monkeypatch):
    """Customer closes the tab mid-reply: the Cal.com booking must still land in the session."""
    import asyncio

    session = sessions.create_session()
    booking = {"uid": "bk_2", "start": "2026-12-02T09:00:00.000Z", "attendees": []}
    tts_calls: list[str] = []
    monkeypatch.setattr(
        routes,
        "stream_bot_response",
        _fake_stream_reply(["Ihr Termin ist gebucht, bis bald im Studio!"], booking=booking),
    )
    monkeypatch.setattr(routes, "_synthesize_or_none", _fake_tts(tts_calls))
    monkeypatch.setattr(routes, "extract_collected_data", lambda *a: ({}, None))

    async def run() -> list[bytes | None]:
        request = routes.ChatMessageRequest(
            session_id=session.id, message="Den ersten bitte", tts_format="pcm"
        )
        ctx = routes._prepare_turn(request)
        out: asyncio.Queue = asyncio.Queue()
        gone = asyncio.Event()
        gone.set()  # client already disconnected
        await routes._run_stream_turn(request, ctx, out, gone, 0.0)
        items = []
        while not out.empty():
            items.append(out.get_nowait())
        return items

    items = asyncio.run(run())

    assert items == [None]  # nothing sent to the vanished client
    assert sessions.get_session(session.id).collected_data.booking.uid == "bk_2"
    history = sessions.get_conversation_history(session.id)
    assert [m["role"] for m in history] == ["user", "assistant"]


def test_stream_rebook_note_is_an_extra_sentence(client, sessions, monkeypatch):
    session = sessions.create_session()
    sessions.update_collected_data(
        session.id,
        routes.CollectedData(
            name="Erika",
            contact_email="alt@example.com",
            booking=routes.BookedAppointment(
                uid="bk_old", start="2026-12-03T09:00:00.000Z", attendee_email="alt@example.com"
            ),
        ),
    )
    monkeypatch.setattr(
        routes, "stream_bot_response", _fake_stream_reply(["Alles klar, ich habe es notiert."])
    )
    monkeypatch.setattr(routes, "_synthesize_or_none", _fake_tts([]))
    monkeypatch.setattr(
        routes, "extract_collected_data", lambda *a: ({"contact_email": "neu@example.com"}, None)
    )
    monkeypatch.setattr(
        routes.calcom,
        "rebook_with_email",
        lambda uid, start, name, email: {
            "uid": "bk_new",
            "start": start,
            "attendees": [{"email": email}],
        },
    )

    resp = client.post(
        "/api/chat/message-stream",
        json={"session_id": session.id, "message": "Neue Mail: neu@example.com", "tts_format": "pcm"},
    )

    events = _events(resp)
    sentences = [e["text"] for e in events if e["type"] == "sentence"]
    assert sentences[0] == "Alles klar, ich habe es notiert."
    assert len(sentences) == 2 and "neu@example.com" in sentences[1]
    done = events[-1]
    assert done["collected_data"]["booking"]["uid"] == "bk_new"
    assert done["response"].endswith(sentences[1])


def test_stream_unexpected_failure_after_sentences_drops_user_turn(client, sessions, monkeypatch):
    session = sessions.create_session()
    monkeypatch.setattr(
        routes, "stream_bot_response", _fake_stream_reply(["Danke, das habe ich verstanden."])
    )
    monkeypatch.setattr(routes, "_synthesize_or_none", _fake_tts([]))

    def broken(*a):
        raise RuntimeError("boom")

    monkeypatch.setattr(routes, "extract_collected_data", broken)

    resp = client.post(
        "/api/chat/message-stream",
        json={"session_id": session.id, "message": "Hallo", "tts_format": "pcm"},
    )

    events = _events(resp)
    assert events[0]["type"] == "sentence"
    assert events[-1] == {"type": "error", "status": 500, "detail": routes.texts.ERR_REPLY_FAILED}
    assert sessions.get_conversation_history(session.id) == []
