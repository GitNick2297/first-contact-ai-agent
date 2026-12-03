from __future__ import annotations

import json
import logging

import httpx

from app.models.schemas import CollectedData
from app.services import email, studio_notify


def _notify() -> bool:
    return studio_notify.notify_studio(
        session_id="s1",
        markdown="# Kundenanfrage",
        filename="anfrage.md",
        data=CollectedData(name="Erika"),
    )


def test_recipients_tolerate_copy_artefacts(monkeypatch):
    monkeypatch.setenv("STUDIO_NOTIFY_EMAIL", '"<studio@example.de>", Team <team@example.de>; x@example.de')
    assert studio_notify.recipients() == ["studio@example.de", "team@example.de", "x@example.de"]


def test_sender_with_surrounding_quotes_is_sent_without_them(provider, monkeypatch):
    monkeypatch.setenv("EMAIL_FROM", '"Clara <clara@example.de>"')
    assert _notify() is True
    assert json.loads(provider.requests[0].content)["from"] == "Clara <clara@example.de>"


def test_invalid_config_is_reported_by_name(monkeypatch):
    monkeypatch.setenv("EMAIL_FROM", "Clara clara@example.de")
    monkeypatch.setenv("STUDIO_NOTIFY_EMAIL", "kein-mail-adresse")
    problems = " ".join(studio_notify.config_problems())
    assert "EMAIL_FROM has an invalid format" in problems
    assert "STUDIO_NOTIFY_EMAIL has an invalid address format" in problems


def test_invalid_sender_is_not_sent(provider, monkeypatch):
    monkeypatch.setenv("EMAIL_FROM", "Clara <clara>")
    assert _notify() is False
    assert provider.requests == []


def test_rejection_log_explains_field_but_masks_addresses(provider, caplog):
    provider.handler = lambda request: httpx.Response(
        422,
        json={
            "name": "validation_error",
            "message": "Invalid `to` field. kunde@privat.de is not a valid address.",
        },
    )
    with caplog.at_level(logging.ERROR):
        assert _notify() is False
    log = caplog.text
    assert "Invalid `to` field" in log
    assert "kunde@privat.de" not in log
    assert "<address>" in log


def test_sender_validation():
    assert email.sender_is_valid("Clara <clara@studio.example.com>")
    assert email.sender_is_valid("clara@example.de")
    assert not email.sender_is_valid("Clara <clara@example>")
    assert not email.sender_is_valid("<E-Mail-Adresse des Studios>")
