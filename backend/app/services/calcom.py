"""Cal.com v2 integration: read availability and create bookings.

Each v2 endpoint family is pinned to its own API version — Cal.com silently
falls back to an older, differently shaped response when the header is wrong.
"""

from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app import texts

logger = logging.getLogger(__name__)

SLOTS_API_VERSION = "2024-09-04"
BOOKINGS_API_VERSION = "2024-08-13"
EVENT_TYPES_API_VERSION = "2024-06-14"

DEFAULT_API_URL = "https://api.cal.com"
DEFAULT_TIME_ZONE = "Europe/Berlin"
DEFAULT_DAYS_AHEAD = 14
DEFAULT_LANGUAGE = "de"
REQUEST_TIMEOUT = 20.0

_event_type_slug_cache: str | None = None


class CalComError(RuntimeError):
    """Raised when Cal.com is unreachable, unconfigured or rejects a request."""


def _api_url() -> str:
    return (os.getenv("CAL_API_URL") or DEFAULT_API_URL).rstrip("/")


def _api_key() -> str:
    key = os.getenv("CAL_API_KEY")
    if not key:
        logger.error("CAL_API_KEY is not set")
        raise CalComError(texts.CAL_ERR_NOT_CONFIGURED)
    return key


def _event_type_id() -> int:
    raw = os.getenv("CAL_EVENT_TYPE_ID")
    if not raw:
        logger.error("CAL_EVENT_TYPE_ID is not set")
        raise CalComError(texts.CAL_ERR_NOT_CONFIGURED)
    try:
        return int(raw)
    except ValueError as exc:
        logger.error("CAL_EVENT_TYPE_ID must be a number")
        raise CalComError(texts.CAL_ERR_NOT_CONFIGURED) from exc


def attendee_language() -> str:
    """Language of Cal.com's own mails to the customer (confirmation, cancel)."""
    return (os.getenv("CAL_LANGUAGE") or DEFAULT_LANGUAGE).strip().lower()


def default_time_zone() -> str:
    return os.getenv("CAL_TIME_ZONE") or DEFAULT_TIME_ZONE


def _headers(api_version: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {_api_key()}",
        "cal-api-version": api_version,
        "Content-Type": "application/json",
    }


def _request(method: str, path: str, api_version: str, **kwargs) -> dict:
    url = f"{_api_url()}{path}"
    try:
        with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
            response = client.request(
                method, url, headers=_headers(api_version), **kwargs
            )
    except httpx.HTTPError as exc:
        logger.error("Cal.com request failed: %s %s – %s", method, path, exc)
        raise CalComError(texts.CAL_ERR_UNREACHABLE) from exc

    if response.status_code >= 400:
        logger.error(
            "Cal.com %s %s -> %s %s", method, path, response.status_code, response.text
        )
        raise CalComError(_friendly_error(response))

    return response.json()


_SLOT_TAKEN_HINTS = ("not available", "already has booking", "no available users")


def _friendly_error(response: httpx.Response) -> str:
    # Cal.com's own message is English and technical: it is logged in
    # _request, the customer-facing text stays German. A taken slot gets its
    # own text so the agent re-offers times instead of blaming the calendar.
    if response.status_code == 409:
        return texts.CAL_ERR_SLOT_TAKEN
    if response.status_code == 400:
        try:
            message = str(((response.json() or {}).get("error") or {}).get("message") or "")
        except (ValueError, AttributeError):
            message = ""
        if any(hint in message.lower() for hint in _SLOT_TAKEN_HINTS):
            return texts.CAL_ERR_SLOT_TAKEN
    if response.status_code in (401, 403):
        return texts.CAL_ERR_DENIED
    if response.status_code == 404:
        return texts.CAL_ERR_EVENT_NOT_FOUND
    return texts.CAL_ERR_GENERIC


def event_type_slug() -> str:
    """The booking endpoint addresses event types by slug, not by id."""
    global _event_type_slug_cache

    configured = os.getenv("CAL_EVENT_TYPE_SLUG")
    if configured:
        return configured
    if _event_type_slug_cache:
        return _event_type_slug_cache

    body = _request(
        "GET", f"/v2/event-types/{_event_type_id()}", EVENT_TYPES_API_VERSION
    )
    slug = (body.get("data") or {}).get("slug")
    if not slug:
        raise CalComError(texts.CAL_ERR_EVENT_UNREADABLE)

    _event_type_slug_cache = slug
    return slug


def event_duration_minutes() -> int | None:
    try:
        body = _request(
            "GET", f"/v2/event-types/{_event_type_id()}", EVENT_TYPES_API_VERSION
        )
        return (body.get("data") or {}).get("lengthInMinutes")
    except CalComError:
        return None


def get_available_slots(
    days_ahead: int = DEFAULT_DAYS_AHEAD,
    time_zone: str | None = None,
    start_date: date | None = None,
) -> dict[str, list[str]]:
    """Free slots grouped by day: {"2026-08-06": ["2026-08-06T09:00:00+02:00", …]}."""
    tz = time_zone or default_time_zone()
    begin = start_date or date.today()
    end = begin + timedelta(days=max(1, days_ahead))

    body = _request(
        "GET",
        "/v2/slots",
        SLOTS_API_VERSION,
        params={
            "eventTypeId": _event_type_id(),
            "start": begin.isoformat(),
            "end": end.isoformat(),
            "timeZone": tz,
        },
    )

    data = body.get("data") or {}
    if not isinstance(data, dict):
        return {}

    slots: dict[str, list[str]] = {}
    for day, entries in data.items():
        starts = [
            entry.get("start")
            for entry in entries
            if isinstance(entry, dict) and entry.get("start")
        ]
        if starts:
            slots[day] = starts
    return dict(sorted(slots.items()))


def create_booking(
    start: str,
    name: str,
    email: str,
    time_zone: str | None = None,
    notes: str | None = None,
) -> dict:
    """Book `start` (ISO 8601) for the given attendee. Returns the booking."""
    payload: dict = {
        "eventTypeSlug": event_type_slug(),
        "start": start,
        "attendee": {
            "name": name,
            "email": email,
            "timeZone": time_zone or default_time_zone(),
            "language": attendee_language(),
        },
    }

    username = os.getenv("CAL_USERNAME")
    if username:
        payload["username"] = username
    if notes:
        payload["bookingFieldsResponses"] = {"notes": notes}

    body = _request("POST", "/v2/bookings", BOOKINGS_API_VERSION, json=payload)
    data = body.get("data") or {}
    if not data:
        raise CalComError(texts.CAL_ERR_NOT_CONFIRMED)
    return data


def cancel_booking(uid: str, reason: str = texts.CANCEL_REASON_CONTACT_UPDATED) -> None:
    if not uid:
        raise CalComError(texts.CAL_ERR_MISSING_UID)
    _request(
        "POST",
        f"/v2/bookings/{uid}/cancel",
        BOOKINGS_API_VERSION,
        json={"cancellationReason": reason},
    )


def rebook_with_email(
    uid: str,
    start: str,
    name: str,
    email: str,
    time_zone: str | None = None,
) -> dict:
    """Move an existing booking onto a new attendee e-mail.

    Cal.com has no attendee-email PATCH that re-sends the confirmation, so we
    cancel the old reservation and create a fresh one for the same slot — that
    triggers a new confirmation mail to the updated address.
    """
    cancel_booking(uid, reason=texts.CANCEL_REASON_EMAIL_UPDATED)
    try:
        return create_booking(
            start=start,
            name=name,
            email=email,
            time_zone=time_zone,
        )
    except CalComError:
        logger.error(
            "Rebook after email change failed for uid=%s start=%s — slot may be free",
            uid,
            start,
        )
        raise


def format_slot_de(iso_start: str, time_zone: str | None = None) -> str:
    """'2026-08-06T09:00:00+02:00' → 'Donnerstag, 6. August um 9 Uhr'.

    Slot listings come back in the requested zone, but a created booking is
    echoed in UTC — so always convert before showing a time to the customer.
    Full hours are written without ":00" so TTS reads "neun Uhr", not
    "neun Uhr null null". No dependency on the server locale.
    """
    try:
        moment = datetime.fromisoformat(iso_start.replace("Z", "+00:00"))
    except ValueError:
        return iso_start

    if moment.tzinfo is not None:
        try:
            moment = moment.astimezone(ZoneInfo(time_zone or default_time_zone()))
        except ZoneInfoNotFoundError:
            pass

    clock = f"{moment.hour} Uhr" if moment.minute == 0 else f"{moment.hour}:{moment.minute:02d} Uhr"
    return (
        f"{texts.WEEKDAYS[moment.weekday()]}, {moment.day}. "
        f"{texts.MONTHS[moment.month - 1]} um {clock}"
    )
