from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from app.api import routes
from app.models.schemas import BookedAppointment, CollectedData

IDLE = 30 * 60


def _session(sessions, *, booked: bool, idle_minutes: float):
    session = sessions.create_session()
    data = CollectedData(
        name="Erika Mustermann",
        contact_email="erika@example.com",
        booking=BookedAppointment(uid="bk_1", start="2026-08-06T07:00:00Z")
        if booked
        else None,
    )
    sessions.update_collected_data(session.id, data)
    session.updated_at = datetime.now() - timedelta(minutes=idle_minutes)
    return session


def test_idle_booked_session_is_auto_submitted(client, sessions, storage, provider):
    session = _session(sessions, booked=True, idle_minutes=31)

    assert asyncio.run(routes.auto_submit_idle_sessions(IDLE)) == 1

    (markdown,) = storage.saved.values()
    assert "Automatisch übermittelt" in markdown
    assert len(provider.requests) == 1
    assert sessions.get_submit_result(session.id).studio_email_sent is True


def test_unbooked_or_recent_sessions_are_left_alone(client, sessions, storage, provider):
    _session(sessions, booked=False, idle_minutes=120)
    _session(sessions, booked=True, idle_minutes=5)

    assert asyncio.run(routes.auto_submit_idle_sessions(IDLE)) == 0
    assert storage.saved == {}
    assert provider.requests == []


def test_manual_submit_after_auto_submit_sends_nothing_new(
    client, sessions, storage, summary_runs, provider
):
    session = _session(sessions, booked=True, idle_minutes=31)
    asyncio.run(routes.auto_submit_idle_sessions(IDLE))

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    assert len(provider.requests) == 1
    assert len(summary_runs) == 1
    # A second sweep finds nothing left to do
    assert asyncio.run(routes.auto_submit_idle_sessions(IDLE)) == 0


def test_manual_submit_is_not_marked_auto(client, sessions, storage):
    session = _session(sessions, booked=True, idle_minutes=0)

    client.post("/api/chat/submit", json={"session_id": session.id})

    (markdown,) = storage.saved.values()
    assert "Automatisch übermittelt" not in markdown


def test_failed_auto_submit_is_retried_later(client, sessions, storage, monkeypatch):
    session = _session(sessions, booked=True, idle_minutes=31)

    def broken_save(filename, content):
        raise OSError("disk full")

    # Remote and local fallback both fail
    monkeypatch.setattr(routes, "_save_summary", broken_save)
    assert asyncio.run(routes.auto_submit_idle_sessions(IDLE)) == 0
    assert session.id in sessions.auto_submit_candidates(IDLE)


def test_summary_failure_still_stores_and_mails(
    client, sessions, storage, provider, monkeypatch
):
    class BrokenSummaryFlow:
        def kickoff(self, inputs):
            raise RuntimeError("OpenAI down")

    monkeypatch.setattr(routes, "SummaryFlow", BrokenSummaryFlow)
    _session(sessions, booked=True, idle_minutes=31)

    assert asyncio.run(routes.auto_submit_idle_sessions(IDLE)) == 1
    (markdown,) = storage.saved.values()
    assert "Zusammenfassung konnte nicht erstellt werden" in markdown
    assert "Erika Mustermann" in markdown
    assert len(provider.requests) == 1


def test_booking_via_book_endpoint_is_auto_submitted(
    client, sessions, storage, provider, monkeypatch
):
    monkeypatch.setattr(
        routes.calcom,
        "create_booking",
        lambda start, name, email, tz: {
            "uid": "bk_9",
            "start": start,
            "attendees": [{"email": email}],
        },
    )
    session = sessions.create_session()

    resp = client.post(
        "/api/chat/book",
        json={
            "session_id": session.id,
            "start": "2026-08-06T07:00:00Z",
            "name": "Max Muster",
            "email": "max@example.com",
        },
    )
    assert resp.status_code == 200
    session.updated_at = datetime.now() - timedelta(minutes=31)

    assert asyncio.run(routes.auto_submit_idle_sessions(IDLE)) == 1
    assert "Max Muster" in provider.json_bodies()[0]["subject"]


def test_changes_are_rejected_while_submitting_and_after(client, sessions):
    session = _session(sessions, booked=True, idle_minutes=0)
    payloads = {
        "/api/chat/message": {"session_id": session.id, "message": "Hallo"},
        "/api/chat/nudge": {"session_id": session.id},
        "/api/chat/book": {"session_id": session.id, "start": "2026-08-07T07:00:00Z"},
    }

    sessions.begin_submit(session.id)
    for path, body in payloads.items():
        assert client.post(path, json=body).status_code == 409, path
    assert client.post("/api/chat/submit", json={"session_id": session.id}).status_code == 409

    sessions.abort_submit(session.id)
    client.post("/api/chat/submit", json={"session_id": session.id})
    for path, body in payloads.items():
        assert client.post(path, json=body).status_code == 400, path


def test_expired_booked_session_is_logged(sessions, monkeypatch, caplog):
    monkeypatch.setenv("CHAT_SESSION_TTL_SECONDS", "60")
    session = _session(sessions, booked=True, idle_minutes=5)

    assert sessions.get_session(session.id) is None
    assert "expired without a submit" in caplog.text
