from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app import texts
from app.models.schemas import CollectedData
from app.services.calcom import default_time_zone

NOT_SPECIFIED = "Nicht angegeben"


def _now_local() -> datetime:
    # Servers (e.g. Railway) run in UTC — the studio reads its own local time.
    try:
        return datetime.now(ZoneInfo(default_time_zone()))
    except ZoneInfoNotFoundError:
        return datetime.now()


def format_date_de(moment: datetime) -> str:
    """'14. Oktober 2026' — independent of the server locale."""
    return f"{moment.day}. {texts.MONTHS[moment.month - 1]} {moment.year}"


def format_time_de(moment: datetime) -> str:
    """'14:30 Uhr' (24 h)."""
    return f"{moment.hour:02d}:{moment.minute:02d} Uhr"


def generate_markdown_summary(
    collected_data: CollectedData,
    conversation_summary: str,
    open_questions: list[str] | None = None,
    recommended_topics: list[str] | None = None,
    auto_submitted: bool = False,
) -> str:
    now = _now_local()
    date_str = format_date_de(now)
    time_str = format_time_de(now)

    booking = collected_data.booking
    if booking:
        booking_str = f"**Gebucht:** {booking.display or booking.start}"
        if booking.uid:
            booking_str += f"  \n_Cal.com-Buchung `{booking.uid}`_"
        if booking.meeting_url:
            booking_str += f"  \n{booking.meeting_url}"
    else:
        booking_str = "Kein Termin gebucht"

    appointment_str = NOT_SPECIFIED
    if collected_data.appointment:
        days = ", ".join(collected_data.appointment.preferred_days) if collected_data.appointment.preferred_days else NOT_SPECIFIED
        time_pref = collected_data.appointment.preferred_time or ""
        appointment_str = f"{days}"
        if time_pref:
            appointment_str += f" – {time_pref}"
        if collected_data.appointment.notes:
            appointment_str += f" ({collected_data.appointment.notes})"

    contact_parts = []
    if collected_data.contact_phone:
        contact_parts.append(f"Telefon: {collected_data.contact_phone}")
    if collected_data.contact_email:
        contact_parts.append(f"E-Mail: {collected_data.contact_email}")
    contact_str = " | ".join(contact_parts) if contact_parts else NOT_SPECIFIED

    special_wishes = ", ".join(collected_data.special_wishes) if collected_data.special_wishes else "Keine"
    appliances = ", ".join(collected_data.appliance_wishes) if collected_data.appliance_wishes else "Keine angegeben"

    open_q = "\n".join(f"- {q}" for q in open_questions) if open_questions else "- Keine offenen Fragen"
    rec_topics = "\n".join(f"- {t}" for t in recommended_topics) if recommended_topics else "- Allgemeine Beratung"

    auto_note = (
        "\n> **Automatisch übermittelt:** Der Kunde hat einen Termin gebucht, "
        "die Anfrage aber nicht selbst abgeschickt.\n"
        if auto_submitted
        else ""
    )

    return f"""# Kundenanfrage – {date_str}

> Erfasst am {date_str} um {time_str} von der KI-Terminassistentin Clara
{auto_note}
---

## Kundendaten

| Feld | Angabe |
|------|--------|
| **Name** | {collected_data.name or NOT_SPECIFIED} |
| **Kontakt** | {contact_str} |

---

## Termin mit dem Küchenexperten

{booking_str}

Genannte Wünsche zum Termin: {appointment_str}

---

## Anforderungen an die Küche

| Feld | Angabe |
|------|--------|
| **Raumsituation** | {collected_data.space_info or NOT_SPECIFIED} |
| **Stil** | {collected_data.style_preference or NOT_SPECIFIED} |

---

## Budget

{collected_data.budget or NOT_SPECIFIED}

---

## Sonderwünsche

{special_wishes}

---

## Gerätewünsche

{appliances}

---

## Besondere Anforderungen

{collected_data.special_requirements or "Keine"}

---

## Zusammenfassung für die Geschäftsführung

{conversation_summary}

---

## Offene Fragen

{open_q}

---

## Empfohlene Gesprächspunkte

{rec_topics}

---

*Automatisch erstellt von der KI-Terminassistentin Clara – {date_str}*
"""


def generate_filename(collected_data: CollectedData) -> str:
    now = _now_local()
    timestamp = now.strftime("%Y%m%d_%H%M%S")
    name = collected_data.name or texts.FILENAME_FALLBACK
    safe_name = "".join(c if c.isalnum() or c in "-_ " else "" for c in name).strip().replace(" ", "_")
    return f"{timestamp}_{safe_name}.md"
