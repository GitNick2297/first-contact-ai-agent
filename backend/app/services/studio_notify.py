"""Notify the studio by e-mail once a customer request has been submitted.

Never raises: a failed notification must not fail the submit. With
STORAGE_BACKEND=none this mail is the only copy of the request, so transient
failures are retried right away and then queued in memory for later retries
(lost on restart — documented in ARCHITECTURE_OVERVIEW §11).
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field

from markdown_it import MarkdownIt

from app.models.schemas import CollectedData
from app.services.email import (
    Attachment,
    EmailError,
    is_valid_address,
    normalize_address,
    send_email,
    sender_from_env,
    sender_is_valid,
)

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_md = MarkdownIt("commonmark", {"html": False}).enable("table")

_HTML_TEMPLATE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<style>
  body {{ font-family: -apple-system, Segoe UI, Helvetica, Arial, sans-serif; color: #1c1917; line-height: 1.5; max-width: 720px; margin: 0 auto; padding: 16px; }}
  h1 {{ font-size: 22px; }} h2 {{ font-size: 18px; margin-top: 24px; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ border: 1px solid #d6d3d1; padding: 6px 10px; text-align: left; vertical-align: top; }}
  blockquote {{ color: #57534e; border-left: 3px solid #d6d3d1; margin: 0; padding-left: 12px; }}
  hr {{ border: none; border-top: 1px solid #e7e5e4; margin: 20px 0; }}
</style>
</head>
<body>
{body}
</body>
</html>
"""


@dataclass(frozen=True)
class StudioEmail:
    subject: str
    html: str
    text: str
    reply_to: str | None = None
    attachments: list[Attachment] = field(default_factory=list)


def is_enabled() -> bool:
    flag = (os.getenv("STUDIO_NOTIFY_ENABLED") or "true").strip().lower()
    return flag in {"1", "true", "yes", "on"} and bool(recipients())


def recipients() -> list[str]:
    """STUDIO_NOTIFY_EMAIL, comma-separated for several recipients."""
    raw = os.getenv("STUDIO_NOTIFY_EMAIL") or ""
    # Tolerate copy artefacts like quotes or "<...>" around the address.
    cleaned = (normalize_address(part) for part in re.split(r"[,;]", raw))
    return [address for address in cleaned if address]


def _single_line(value: str) -> str:
    return " ".join(value.split())


def build_subject(data: CollectedData) -> str:
    name = _single_line(data.name or "") or "Unbekannt"
    booking = data.booking
    appointment = (booking.display or booking.start) if booking else ""
    appointment = _single_line(appointment or "") or "ohne Termin"
    return f"Neue Kundenanfrage: {name} – Termin {appointment}"


def valid_reply_to(email: str | None) -> str | None:
    candidate = (email or "").strip()
    return candidate if _EMAIL_RE.match(candidate) else None


def render_html(markdown: str) -> str:
    # html=False escapes any raw HTML the customer typed into the conversation
    return _HTML_TEMPLATE.format(body=_md.render(markdown))


def compose_studio_email(
    markdown: str, filename: str, data: CollectedData
) -> StudioEmail:
    return StudioEmail(
        subject=build_subject(data),
        html=render_html(markdown),
        text=markdown,
        reply_to=valid_reply_to(data.contact_email),
        attachments=[
            Attachment(
                filename=filename,
                content=markdown.encode("utf-8"),
                content_type="text/markdown; charset=utf-8",
            )
        ],
    )


# Attempts inside the submit request before queueing. One attempt keeps the
# customer's spinner short; the sweeper retries queued mails every minute.
RETRY_DELAYS: tuple[float, ...] = (0.0,)
DEFAULT_PENDING_MAX_HOURS = 24.0


@dataclass
class _PendingMail:
    mail: StudioEmail
    to: list[str]
    first_failed_at: float


_pending: dict[str, _PendingMail] = {}
_pending_lock = threading.Lock()


def _pending_max_age_seconds() -> float:
    try:
        hours = float(os.getenv("STUDIO_NOTIFY_RETRY_HOURS") or DEFAULT_PENDING_MAX_HOURS)
    except ValueError:
        hours = DEFAULT_PENDING_MAX_HOURS
    return max(0.0, hours) * 3600


def _send(session_id: str, mail: StudioEmail, to: list[str]) -> str:
    return send_email(
        to=to,
        subject=mail.subject,
        html=mail.html,
        text=mail.text,
        reply_to=mail.reply_to,
        attachments=mail.attachments,
        # Same key on every retry: Resend never delivers the same summary twice.
        idempotency_key=f"studio-summary-{session_id}",
    )


def notify_studio(
    *, session_id: str, markdown: str, filename: str, data: CollectedData
) -> bool:
    """Send the summary to the studio. Returns True only if the provider accepted it.

    Transient failures are retried, then queued for `retry_pending_mails`.
    """
    if not is_enabled():
        if _mail_is_only_copy():
            logger.error(
                "Studio e-mail disabled or STUDIO_NOTIFY_EMAIL not set while "
                "STORAGE_BACKEND=none – request of session %s is lost",
                session_id,
            )
        else:
            logger.info("Studio notification disabled or STUDIO_NOTIFY_EMAIL not set")
        return False

    try:
        mail = compose_studio_email(markdown, filename, data)
        to = recipients()
    except Exception:
        logger.exception("Studio e-mail could not be composed for session %s", session_id)
        return False

    last_error: EmailError | None = None
    for delay in RETRY_DELAYS:
        if delay:
            time.sleep(delay)
        try:
            message_id = _send(session_id, mail, to)
        except EmailError as e:
            last_error = e
            if not e.retryable:
                break
            logger.warning("Studio e-mail attempt failed for session %s: %s", session_id, e)
            continue
        except Exception:
            logger.exception("Studio e-mail crashed for session %s", session_id)
            return False
        logger.info("Studio e-mail sent for session %s (id=%s)", session_id, message_id)
        return True

    if last_error is not None and last_error.retryable:
        with _pending_lock:
            _pending[session_id] = _PendingMail(mail, to, time.monotonic())
        logger.error(
            "Studio e-mail failed for session %s: %s – queued for retry", session_id, last_error
        )
    else:
        suffix = " – request is lost (STORAGE_BACKEND=none)" if _mail_is_only_copy() else ""
        logger.error("Studio e-mail failed for session %s: %s%s", session_id, last_error, suffix)
    return False


def _mail_is_only_copy() -> bool:
    return (os.getenv("STORAGE_BACKEND") or "none").strip().lower() == "none"


def config_problems() -> list[str]:
    """Names of missing settings that make the studio e-mail impossible (no values)."""
    problems = []
    if (os.getenv("STUDIO_NOTIFY_ENABLED") or "true").strip().lower() not in {"1", "true", "yes", "on"}:
        problems.append("STUDIO_NOTIFY_ENABLED is off")
    to = recipients()
    if not to:
        problems.append("STUDIO_NOTIFY_EMAIL")
    elif not all(is_valid_address(address) for address in to):
        problems.append("STUDIO_NOTIFY_EMAIL has an invalid address format")
    if not (os.getenv("RESEND_API_KEY") or "").strip():
        problems.append("RESEND_API_KEY")
    sender = sender_from_env()
    if not sender:
        problems.append("EMAIL_FROM")
    elif not sender_is_valid(sender):
        problems.append("EMAIL_FROM has an invalid format (expected 'Name <address@domain>')")
    return problems


def warn_if_mail_is_unsafe() -> None:
    """Startup check: with STORAGE_BACKEND=none the mail is the only copy of a request."""
    problems = config_problems()
    if problems and _mail_is_only_copy():
        logger.error(
            "STORAGE_BACKEND=none but the studio e-mail cannot be sent (%s) – "
            "customer requests will be lost",
            ", ".join(problems),
        )


def pending_count() -> int:
    with _pending_lock:
        return len(_pending)


def retry_pending_mails() -> int:
    """One more attempt for every queued studio mail. Returns how many were sent.

    Called periodically by the background sweeper in main.py.
    """
    with _pending_lock:
        items = list(_pending.items())
    sent = 0
    max_age = _pending_max_age_seconds()
    for session_id, item in items:
        try:
            message_id = _send(session_id, item.mail, item.to)
        except EmailError as e:
            if not e.retryable or time.monotonic() - item.first_failed_at >= max_age:
                with _pending_lock:
                    _pending.pop(session_id, None)
                logger.error(
                    "Studio e-mail for session %s given up after retries: %s", session_id, e
                )
            continue
        except Exception:
            logger.exception("Studio e-mail retry crashed for session %s", session_id)
            continue
        with _pending_lock:
            _pending.pop(session_id, None)
        sent += 1
        logger.info("Queued studio e-mail sent for session %s (id=%s)", session_id, message_id)
    return sent
