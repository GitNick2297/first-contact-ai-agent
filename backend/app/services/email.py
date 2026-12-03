"""Transactional e-mail via an HTTP provider API (Resend by default).

HTTP instead of SMTP on purpose: many PaaS hosts (e.g. Railway) block
outbound SMTP. Keep the surface to a single `send_email(...)` so the provider
can be swapped later without touching callers.
"""

from __future__ import annotations

import base64
import logging
import os
import re
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)

DEFAULT_PROVIDER = "resend"
RESEND_API_URL = "https://api.resend.com/emails"
# Total budget stays short: the submit response waits for the mail.
REQUEST_TIMEOUT = httpx.Timeout(10.0, connect=5.0)

_ADDRESS_RE = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[A-Za-z]{2,}$")
# "Name <addr>" or a bare address (Resend accepts both for `from`).
_SENDER_RE = re.compile(r"^(?:[^<>\"]*<([^<>]+)>|([^<>\s]+))$")
_ANY_ADDRESS_RE = re.compile(r"[^@\s<>\"'`,;:()]+@[^@\s<>\"'`,;:()]+")


class EmailError(RuntimeError):
    """Raised when the e-mail provider is unconfigured, unreachable or rejects a mail.

    `retryable` is True for transient problems (network, 429, 5xx) where trying
    again later can succeed; config errors and other rejections are final.
    """

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes
    content_type: str = "application/octet-stream"


def _provider() -> str:
    return (os.getenv("EMAIL_PROVIDER") or DEFAULT_PROVIDER).strip().lower()


def strip_quotes(value: str) -> str:
    """Trim whitespace and one pair of surrounding quotes (a common copy artefact)."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    return value


def is_valid_address(value: str) -> bool:
    return bool(_ADDRESS_RE.match(value))


def normalize_address(value: str) -> str:
    """'"<a@b.de>"', 'Studio <a@b.de>' or ' a@b.de ' -> 'a@b.de'."""
    value = strip_quotes(value)
    match = re.search(r"<([^<>]+)>", value)
    if match:
        value = match.group(1)
    return strip_quotes(value)


def sender_from_env() -> str:
    """EMAIL_FROM with copy artefacts removed; '' if unset."""
    return strip_quotes(os.getenv("EMAIL_FROM") or "")


def sender_is_valid(sender: str) -> bool:
    match = _SENDER_RE.match(sender)
    if not match:
        return False
    return is_valid_address((match.group(1) or match.group(2) or "").strip())


def _sender() -> str:
    sender = sender_from_env()
    if not sender:
        raise EmailError("EMAIL_FROM is not set")
    if not sender_is_valid(sender):
        raise EmailError(
            "EMAIL_FROM has an invalid format (expected 'Name <address@domain>')"
        )
    return sender


def send_email(
    *,
    to: str | list[str],
    subject: str,
    html: str,
    text: str,
    reply_to: str | None = None,
    attachments: list[Attachment] | None = None,
    idempotency_key: str | None = None,
) -> str:
    """Send one e-mail and return the provider's message id."""
    provider = _provider()
    if provider == "resend":
        return _send_resend(
            to=to,
            subject=subject,
            html=html,
            text=text,
            reply_to=reply_to,
            attachments=attachments or [],
            idempotency_key=idempotency_key,
        )
    raise EmailError(f"Unknown EMAIL_PROVIDER: {provider}")


def _send_resend(
    *,
    to: str | list[str],
    subject: str,
    html: str,
    text: str,
    reply_to: str | None,
    attachments: list[Attachment],
    idempotency_key: str | None,
) -> str:
    api_key = os.getenv("RESEND_API_KEY")
    if not api_key:
        raise EmailError("RESEND_API_KEY is not set")

    payload: dict = {
        "from": _sender(),
        "to": to if isinstance(to, list) else [to],
        "subject": subject,
        "html": html,
        "text": text,
    }
    if reply_to:
        payload["reply_to"] = reply_to
    if attachments:
        payload["attachments"] = [
            {
                "filename": a.filename,
                "content": base64.b64encode(a.content).decode("ascii"),
                "content_type": a.content_type,
            }
            for a in attachments
        ]

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key[:256]

    try:
        with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
            response = client.post(RESEND_API_URL, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        raise EmailError(
            f"E-mail provider unreachable ({type(exc).__name__})", retryable=True
        ) from exc

    if response.status_code >= 400:
        # Resend's message names the faulty field; addresses are masked.
        raise EmailError(
            f"E-mail provider rejected the mail ({response.status_code} "
            f"{_error_name(response)}: {_error_message(response)})",
            # 409: same idempotency key still in flight at Resend → try again later
            retryable=response.status_code in (409, 429) or response.status_code >= 500,
        )

    try:
        message_id = str(response.json().get("id") or "")
    except ValueError:
        message_id = ""
    return message_id


def _error_name(response: httpx.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict) and body.get("name"):
            return str(body["name"])
    except ValueError:
        pass
    return "unknown_error"


def _error_message(response: httpx.Response) -> str:
    """Provider explanation with every e-mail address masked (no customer data in logs)."""
    try:
        body = response.json()
        message = str(body.get("message") or "") if isinstance(body, dict) else ""
    except ValueError:
        message = ""
    message = _ANY_ADDRESS_RE.sub("<address>", " ".join(message.split()))
    return message[:300] or "no details"
