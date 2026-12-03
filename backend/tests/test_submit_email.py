from __future__ import annotations

import base64
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.models.schemas import BookedAppointment, CollectedData
from app.services import studio_notify


def _session_with_data(sessions, **overrides):
    session = sessions.create_session()
    data = CollectedData(
        name="Erika Mustermann",
        contact_email="erika@example.com",
        style_preference="modern",
        booking=BookedAppointment(
            uid="bk_1",
            start="2026-08-06T07:00:00Z",
            display="Donnerstag, 6. August um 9 Uhr",
        ),
    ).model_copy(update=overrides)
    sessions.update_collected_data(session.id, data)
    return session


def test_submit_sends_studio_email(client, sessions, storage, provider):
    session = _session_with_data(sessions)

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["studio_email_sent"] is True
    assert len(storage.saved) == 1
    filename, markdown = next(iter(storage.saved.items()))

    assert len(provider.requests) == 1
    request = provider.requests[0]
    assert str(request.url) == "https://api.resend.com/emails"
    assert request.headers["Authorization"] == "Bearer re_test_key"
    assert request.headers["Idempotency-Key"] == f"studio-summary-{session.id}"

    payload = provider.json_bodies()[0]
    assert payload["from"] == "Clara <onboarding@resend.dev>"
    assert payload["to"] == ["studio@example.com"]
    assert payload["subject"] == (
        "Neue Kundenanfrage: Erika Mustermann – Termin Donnerstag, 6. August um 9 Uhr"
    )
    assert payload["reply_to"] == "erika@example.com"
    assert payload["text"] == markdown
    assert "<table>" in payload["html"]

    (attachment,) = payload["attachments"]
    assert attachment["filename"] == filename
    assert attachment["content_type"] == "text/markdown; charset=utf-8"
    assert base64.b64decode(attachment["content"]).decode("utf-8") == markdown


def test_provider_error_does_not_fail_submit(client, sessions, storage, provider, caplog):
    provider.handler = lambda request: httpx.Response(
        422, json={"name": "validation_error", "message": "bad to@example.com"}
    )
    session = _session_with_data(sessions)

    with caplog.at_level(logging.ERROR):
        resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert resp.json()["studio_email_sent"] is False
    assert len(storage.saved) == 1
    assert "Studio e-mail failed" in caplog.text
    assert "422 validation_error" in caplog.text
    # Neither the key nor the provider's free text (may echo addresses) is logged
    assert "re_test_key" not in caplog.text
    assert "to@example.com" not in caplog.text


def test_provider_timeout_does_not_fail_submit(client, sessions, storage, provider, caplog):
    def timeout(request):
        raise httpx.ReadTimeout("timed out", request=request)

    provider.handler = timeout
    session = _session_with_data(sessions)

    with caplog.at_level(logging.ERROR):
        resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    assert resp.json()["studio_email_sent"] is False
    assert len(storage.saved) == 1
    assert "unreachable" in caplog.text


def test_disabled_feature_sends_nothing(client, sessions, provider, monkeypatch):
    monkeypatch.setenv("STUDIO_NOTIFY_ENABLED", "false")
    session = _session_with_data(sessions)

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    assert resp.json()["studio_email_sent"] is False
    assert provider.requests == []


def test_missing_api_key_sends_nothing(client, sessions, storage, provider, monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY")
    session = _session_with_data(sessions)

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    assert resp.json()["studio_email_sent"] is False
    assert provider.requests == []
    assert len(storage.saved) == 1


def test_missing_recipient_sends_nothing(client, sessions, provider, monkeypatch):
    monkeypatch.delenv("STUDIO_NOTIFY_EMAIL")
    session = _session_with_data(sessions)

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    assert resp.json()["studio_email_sent"] is False
    assert provider.requests == []


def test_second_submit_does_not_send_again(
    client, sessions, storage, summary_runs, provider
):
    session = _session_with_data(sessions)

    first = client.post("/api/chat/submit", json={"session_id": session.id})
    second = client.post("/api/chat/submit", json={"session_id": session.id})

    assert first.status_code == second.status_code == 200
    assert second.json() == first.json()
    assert len(provider.requests) == 1
    assert len(summary_runs) == 1
    assert len(storage.saved) == 1


def test_submit_in_progress_is_rejected(client, sessions, provider):
    session = _session_with_data(sessions)
    assert sessions.begin_submit(session.id) is True

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 409
    assert provider.requests == []


def test_failed_summary_releases_submit_claim(client, sessions, storage, monkeypatch):
    session = _session_with_data(sessions)

    def broken_save(filename, content):
        raise OSError("disk full")

    # Remote and local fallback both fail
    monkeypatch.setattr(routes, "_save_summary", broken_save)
    client = TestClient(client.app, raise_server_exceptions=False)

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 500
    assert sessions.begin_submit(session.id) is True


def test_multiple_recipients_from_env(client, sessions, provider, monkeypatch):
    monkeypatch.setenv("STUDIO_NOTIFY_EMAIL", " a@x.de, b@y.de ,,")
    session = _session_with_data(sessions)

    client.post("/api/chat/submit", json={"session_id": session.id})

    assert provider.json_bodies()[0]["to"] == ["a@x.de", "b@y.de"]


@pytest.mark.parametrize("bad_email", ["not an email", "erika@example.com>", "a@b"])
def test_no_reply_to_without_valid_customer_email(client, sessions, provider, bad_email):
    session = _session_with_data(sessions, contact_email=bad_email)

    client.post("/api/chat/submit", json={"session_id": session.id})

    assert "reply_to" not in provider.json_bodies()[0]


def test_subject_is_single_line_and_handles_missing_data():
    data = CollectedData(name="Evil\r\nBcc: x@example.com")
    assert studio_notify.build_subject(data) == (
        "Neue Kundenanfrage: Evil Bcc: x@example.com – Termin ohne Termin"
    )
    assert studio_notify.build_subject(CollectedData()) == (
        "Neue Kundenanfrage: Unbekannt – Termin ohne Termin"
    )


def test_customer_html_is_escaped():
    html = studio_notify.render_html("## Wünsche\n\n<script>alert(1)</script>")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_storage_failure_falls_back_to_local_disk(
    client, sessions, provider, monkeypatch, tmp_path
):
    def broken_storage():
        raise ConnectionError("supabase unreachable")

    monkeypatch.setattr(routes, "get_storage", broken_storage)
    monkeypatch.setenv("STORAGE_PATH", str(tmp_path))
    session = _session_with_data(sessions)

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    assert resp.json()["studio_email_sent"] is True
    (saved,) = tmp_path.glob("*.md")
    assert saved.read_text(encoding="utf-8") == resp.json()["summary_markdown"]
