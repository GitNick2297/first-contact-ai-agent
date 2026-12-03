from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from app import texts
from app.models.schemas import BookedAppointment, CollectedData
from app.services import calcom
from app.services import markdown as markdown_service


@pytest.fixture(autouse=True)
def berlin(monkeypatch):
    monkeypatch.setenv("CAL_TIME_ZONE", "Europe/Berlin")


# --- format_slot_de ---


@pytest.mark.parametrize(
    ("iso", "expected"),
    [
        # Summer time (CEST, UTC+2): 07:00 UTC → 9 Uhr
        ("2026-08-06T07:00:00Z", "Donnerstag, 6. August um 9 Uhr"),
        # Winter time (CET, UTC+1): 08:00 UTC → 9 Uhr
        ("2026-12-03T08:00:00Z", "Donnerstag, 3. Dezember um 9 Uhr"),
        # Offset input as returned by /v2/slots
        ("2026-08-06T14:30:00.000+02:00", "Donnerstag, 6. August um 14:30 Uhr"),
        # UTC with offset notation, crossing midnight into the next day
        ("2026-03-01T23:15:00+00:00", "Montag, 2. März um 0:15 Uhr"),
        # DST switch day (29 March 2026): 01:30 UTC → 3:30 Uhr CEST
        ("2026-03-29T01:30:00Z", "Sonntag, 29. März um 3:30 Uhr"),
    ],
)
def test_format_slot_de(iso, expected):
    assert calcom.format_slot_de(iso) == expected


def test_format_slot_de_returns_invalid_input_unchanged():
    assert calcom.format_slot_de("kein Datum") == "kein Datum"


def test_format_slot_de_uses_configured_time_zone(monkeypatch):
    monkeypatch.setenv("CAL_TIME_ZONE", "Europe/London")
    assert calcom.format_slot_de("2026-08-06T07:00:00Z") == "Donnerstag, 6. August um 8 Uhr"


# --- Cal.com booking payload ---


def _capture_booking(monkeypatch) -> list[dict]:
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(201, json={"data": {"uid": "u1", "start": "2026-08-06T07:00:00Z"}})

    real_client = httpx.Client

    def client_factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(calcom.httpx, "Client", client_factory)
    monkeypatch.setenv("CAL_API_KEY", "cal_test")
    monkeypatch.setenv("CAL_EVENT_TYPE_SLUG", "beratung")
    return sent


def test_booking_payload_language_is_german(monkeypatch):
    monkeypatch.delenv("CAL_LANGUAGE", raising=False)
    sent = _capture_booking(monkeypatch)

    calcom.create_booking("2026-08-06T07:00:00Z", "Erika Muster", "erika@example.com")

    assert sent[0]["attendee"]["language"] == "de"


def test_booking_payload_language_from_env(monkeypatch):
    monkeypatch.setenv("CAL_LANGUAGE", "EN")
    sent = _capture_booking(monkeypatch)

    calcom.create_booking("2026-08-06T07:00:00Z", "Erika Muster", "erika@example.com")

    assert sent[0]["attendee"]["language"] == "en"


def test_calcom_errors_are_german(monkeypatch):
    def handler(request):
        return httpx.Response(400, json={"error": {"message": "Event type requires location"}})

    real_client = httpx.Client
    monkeypatch.setattr(
        calcom.httpx,
        "Client",
        lambda *a, **k: real_client(*a, **{**k, "transport": httpx.MockTransport(handler)}),
    )
    monkeypatch.setenv("CAL_API_KEY", "cal_test")
    monkeypatch.setenv("CAL_EVENT_TYPE_SLUG", "beratung")

    with pytest.raises(calcom.CalComError) as exc:
        calcom.create_booking("2026-08-06T07:00:00Z", "Erika", "erika@example.com")
    assert str(exc.value) == texts.CAL_ERR_GENERIC


# --- Markdown summary ---


def test_markdown_is_german_with_local_date(monkeypatch):
    fixed = datetime(2026, 10, 14, 12, 30, tzinfo=ZoneInfo("UTC")).astimezone(
        ZoneInfo("Europe/Berlin")
    )
    monkeypatch.setattr(markdown_service, "_now_local", lambda: fixed)
    data = CollectedData(
        name="Erika Muster",
        contact_email="erika@example.com",
        budget="10.000 € bis 20.000 €",
        special_wishes=["Kochinsel"],
        booking=BookedAppointment(
            uid="u1",
            start="2026-10-20T08:00:00Z",
            display=calcom.format_slot_de("2026-10-20T08:00:00Z"),
        ),
    )

    md = markdown_service.generate_markdown_summary(data, "Kurzfassung.", ["Gasanschluss?"], None)

    assert md.startswith("# Kundenanfrage – 14. Oktober 2026")
    assert "um 14:30 Uhr" in md  # 12:30 UTC → 14:30 CEST
    assert "**Gebucht:** Dienstag, 20. Oktober um 10 Uhr" in md
    assert "| **Raumsituation** | Nicht angegeben |" in md
    assert "Kochinsel" in md and "10.000 € bis 20.000 €" in md
    assert "- Allgemeine Beratung" in md


def test_date_and_time_formatters():
    moment = datetime(2026, 3, 5, 9, 7)
    assert markdown_service.format_date_de(moment) == "5. März 2026"
    assert markdown_service.format_time_de(moment) == "09:07 Uhr"


def test_filename_fallback_is_german(monkeypatch):
    monkeypatch.setattr(markdown_service, "_now_local", lambda: datetime(2026, 1, 2, 3, 4, 5))
    assert markdown_service.generate_filename(CollectedData()) == "20260102_030405_unbekannt.md"


# --- Welcome texts and the frontend intro tour ---


@pytest.mark.parametrize(
    ("message", "markers"),
    [
        (
            texts.WELCOME_MESSAGE_VOICE,
            [texts.INTRO_MARKER_SIDEBAR, texts.INTRO_MARKER_CHATLOG_VOICE, texts.INTRO_MARKER_INPUT_VOICE, texts.INTRO_MARKER_END],
        ),
        (
            texts.WELCOME_MESSAGE_TEXT,
            [texts.INTRO_MARKER_SIDEBAR, texts.INTRO_MARKER_CHATLOG_TEXT, texts.INTRO_MARKER_INPUT_TEXT, texts.INTRO_MARKER_END],
        ),
    ],
)
def test_welcome_contains_intro_markers_in_order(message, markers):
    positions = [message.index(m) for m in markers]
    assert positions == sorted(positions)


def test_frontend_intro_markers_match_backend():
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "texts.ts"
    if not path.exists():
        pytest.skip("frontend not present (backend-only checkout)")
    frontend_texts = path.read_text(encoding="utf-8")
    for name, value in vars(texts).items():
        if name.startswith("INTRO_MARKER_"):
            assert f'"{value}"' in frontend_texts, f"{name} missing in frontend texts.ts"


def test_welcome_is_formal_and_speakable():
    for message in (texts.WELCOME_MESSAGE_VOICE, texts.WELCOME_MESSAGE_TEXT):
        assert "Sie" in message
        for informal in (" du ", " dich ", " dir ", " dein"):
            assert informal not in message.lower()
        assert "(" not in message and "z. B." not in message


# --- Env defaults: empty values must not drop the German settings ---


def test_tts_empty_env_values_fall_back_to_german_defaults(monkeypatch):
    from app.services import tts

    monkeypatch.setenv("TTS_INSTRUCTIONS", "")
    monkeypatch.setenv("TTS_VOICE", "  ")
    monkeypatch.setenv("TTS_MODEL", "")
    model, voice, instructions = tts.tts_settings()
    assert (model, voice) == (tts.DEFAULT_TTS_MODEL, "marin")
    assert instructions == tts.DEFAULT_TTS_INSTRUCTIONS
    assert "Hochdeutsch" in instructions


def test_tts_env_values_are_used(monkeypatch):
    from app.services import tts

    monkeypatch.setenv("TTS_VOICE", "Cedar")
    monkeypatch.setenv("TTS_INSTRUCTIONS", "Sprich ruhig.")
    _, voice, instructions = tts.tts_settings()
    assert (voice, instructions) == ("cedar", "Sprich ruhig.")


# --- Cal.com: a taken slot is reported as such ---


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (409, {"error": {"message": "Conflict"}}),
        (400, {"error": {"message": "User either already has booking at this time or is not available"}}),
    ],
)
def test_taken_slot_gets_its_own_german_error(monkeypatch, status, body):
    real_client = httpx.Client
    monkeypatch.setattr(
        calcom.httpx,
        "Client",
        lambda *a, **k: real_client(
            *a, **{**k, "transport": httpx.MockTransport(lambda r: httpx.Response(status, json=body))}
        ),
    )
    monkeypatch.setenv("CAL_API_KEY", "cal_test")
    monkeypatch.setenv("CAL_EVENT_TYPE_SLUG", "beratung")

    with pytest.raises(calcom.CalComError) as exc:
        calcom.create_booking("2026-08-06T07:00:00Z", "Erika", "erika@example.com")
    assert str(exc.value) == texts.CAL_ERR_SLOT_TAKEN


@pytest.mark.parametrize(
    "message", [texts.WELCOME_MESSAGE_VOICE_COMPACT, texts.WELCOME_MESSAGE_TEXT_COMPACT]
)
def test_compact_welcome_has_no_directions_but_desktop_hint(message):
    # Phones show neither the notes panel nor (in voice mode) the transcript
    for marker in (texts.INTRO_MARKER_SIDEBAR, texts.INTRO_MARKER_CHATLOG_VOICE, texts.INTRO_MARKER_CHATLOG_TEXT):
        assert marker not in message
    assert "Computer" in message
    assert message.endswith(f"{texts.INTRO_MARKER_END}: Wie darf ich Sie ansprechen?")
    for informal in (" du ", " dich ", " dir ", " dein"):
        assert informal not in message.lower()
    assert "(" not in message


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"mode": "voice"}, texts.WELCOME_MESSAGE_VOICE),
        ({"mode": "text"}, texts.WELCOME_MESSAGE_TEXT),
        ({"mode": "voice", "compact": True}, texts.WELCOME_MESSAGE_VOICE_COMPACT),
        ({"mode": "text", "compact": True}, texts.WELCOME_MESSAGE_TEXT_COMPACT),
    ],
)
def test_new_session_picks_welcome_for_screen_size(client, payload, expected):
    resp = client.post("/api/chat/new-session", json=payload)
    assert resp.status_code == 200
    assert resp.json()["welcome_message"] == expected
