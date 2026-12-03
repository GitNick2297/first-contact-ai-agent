from __future__ import annotations

import httpx

from app.models.schemas import CollectedData
from app.services import storage, studio_notify


def _notify(session_id: str = "s1") -> bool:
    return studio_notify.notify_studio(
        session_id=session_id,
        markdown="# Kundenanfrage",
        filename="anfrage.md",
        data=CollectedData(name="Erika"),
    )


def test_storage_none_is_default_and_keeps_nothing(monkeypatch, tmp_path):
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    backend = storage.get_storage()
    assert isinstance(backend, storage.NoStorage)
    assert backend.save("x.md", "inhalt") == ""
    assert not any(tmp_path.rglob("*.md"))


def test_submit_with_storage_none_writes_no_file(client, sessions, provider, monkeypatch, tmp_path):
    from app.api import routes

    monkeypatch.setattr(routes, "get_storage", storage.get_storage)  # real factory
    monkeypatch.setenv("STORAGE_BACKEND", "none")
    session = sessions.create_session()

    resp = client.post("/api/chat/submit", json={"session_id": session.id})

    assert resp.status_code == 200
    assert resp.json()["file_path"] == ""
    assert resp.json()["studio_email_sent"] is True
    assert not any(tmp_path.rglob("*.md"))


def test_transient_failure_is_queued_and_retried_with_same_key(provider):
    answers = iter([httpx.Response(503, json={"name": "unavailable"}), httpx.Response(200, json={"id": "ok"})])
    provider.handler = lambda request: next(answers)

    assert _notify() is False  # one attempt inside the request, then queued
    assert studio_notify.pending_count() == 1
    assert studio_notify.retry_pending_mails() == 1
    assert studio_notify.pending_count() == 0
    # Same idempotency key on both attempts → Resend never sends twice
    keys = {r.headers["Idempotency-Key"] for r in provider.requests}
    assert keys == {"studio-summary-s1"}


def test_several_immediate_attempts_when_configured(provider, monkeypatch):
    monkeypatch.setattr(studio_notify, "RETRY_DELAYS", (0.0, 0.0))
    answers = iter([httpx.Response(500, json={}), httpx.Response(200, json={"id": "ok"})])
    provider.handler = lambda request: next(answers)

    assert _notify() is True
    assert len(provider.requests) == 2


def test_persistent_failure_is_queued_and_sent_later(provider):
    provider.handler = lambda request: httpx.Response(500, json={"name": "internal"})

    assert _notify() is False
    assert len(provider.requests) == 1
    assert studio_notify.pending_count() == 1
    assert studio_notify.retry_pending_mails() == 0  # still failing, stays queued
    assert studio_notify.pending_count() == 1

    provider.handler = lambda request: httpx.Response(200, json={"id": "later"})
    assert studio_notify.retry_pending_mails() == 1
    assert studio_notify.pending_count() == 0


def test_idempotency_conflict_is_retryable(provider):
    provider.handler = lambda request: httpx.Response(409, json={"name": "concurrent_idempotent_requests"})

    assert _notify() is False
    assert studio_notify.pending_count() == 1


def test_final_rejection_is_not_retried_or_queued(provider):
    provider.handler = lambda request: httpx.Response(422, json={"name": "validation_error"})

    assert _notify() is False
    assert len(provider.requests) == 1
    assert studio_notify.pending_count() == 0


def test_queue_gives_up_after_max_age(provider, monkeypatch, caplog):
    provider.handler = lambda request: httpx.Response(500, json={"name": "internal"})
    _notify()
    monkeypatch.setenv("STUDIO_NOTIFY_RETRY_HOURS", "0")

    assert studio_notify.retry_pending_mails() == 0
    assert studio_notify.pending_count() == 0
    assert "given up" in caplog.text


def test_missing_config_is_not_queued(provider, monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY")

    assert _notify() is False
    assert provider.requests == []
    assert studio_notify.pending_count() == 0


def test_disabled_mail_with_storage_none_logs_error(monkeypatch, caplog):
    monkeypatch.setenv("STORAGE_BACKEND", "none")
    monkeypatch.setenv("STUDIO_NOTIFY_ENABLED", "false")

    assert _notify() is False
    assert any(r.levelname == "ERROR" and "lost" in r.message for r in caplog.records)


def test_startup_check_names_missing_settings(monkeypatch, caplog):
    monkeypatch.setenv("STORAGE_BACKEND", "none")
    monkeypatch.delenv("RESEND_API_KEY")

    studio_notify.warn_if_mail_is_unsafe()

    assert "RESEND_API_KEY" in caplog.text and "re_test_key" not in caplog.text


def test_startup_check_quiet_when_configured(caplog):
    studio_notify.warn_if_mail_is_unsafe()
    assert "will be lost" not in caplog.text
