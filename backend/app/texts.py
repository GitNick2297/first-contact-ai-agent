"""All fixed German texts the customer or the studio sees, in one place.

Spoken texts (welcome, confirmations) are written for TTS: short sentences,
no brackets, no abbreviations like "z. B.", times as "9 Uhr".
LLM prompts live in `app/agents/prompts.py`.
"""

from __future__ import annotations

# --- Calendar formatting (no dependency on the server locale) ---

WEEKDAYS = [
    "Montag",
    "Dienstag",
    "Mittwoch",
    "Donnerstag",
    "Freitag",
    "Samstag",
    "Sonntag",
]

MONTHS = [
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
]

# --- Welcome ---
# The frontend intro tour looks for these exact phrases to highlight the
# matching screen areas (frontend/src/lib/texts.ts → INTRO_MARKERS).
# Change both sides together; tests/test_localization.py checks they exist.
INTRO_MARKER_SIDEBAR = "Rechts sehen Sie"
INTRO_MARKER_CHATLOG_VOICE = "Links finden Sie"
INTRO_MARKER_CHATLOG_TEXT = "In der Mitte finden Sie"
INTRO_MARKER_INPUT_VOICE = "Sprechen Sie einfach"
INTRO_MARKER_INPUT_TEXT = "Schreiben Sie mir einfach"
INTRO_MARKER_END = "Und jetzt zu Ihnen"

_INTRO_GREETING = (
    "Herzlich willkommen! Ich bin Clara, Ihre Assistentin für die Buchung Ihres "
    "persönlichen Küchentermins. In diesem Termin berät Sie einer unserer "
    "Küchenexperten ganz persönlich. Damit er sich gut auf Sie vorbereiten kann, "
    "nehme ich vorab die wichtigsten Eckdaten Ihres Küchenprojekts auf. Wenn dabei "
    "etwas unklar ist, fragen Sie mich einfach jederzeit. "
)

_INTRO_COMMON = (
    _INTRO_GREETING
    + f"{INTRO_MARKER_SIDEBAR} alles, was ich mir während unseres Gesprächs notiere. "
    "Am Ende können Sie alles in Ruhe prüfen und anpassen. "
)

_OUTRO_COMMON = f"{INTRO_MARKER_END}: Wie darf ich Sie ansprechen?"

WELCOME_MESSAGE_VOICE = (
    _INTRO_COMMON
    + f"{INTRO_MARKER_CHATLOG_VOICE} unseren Gesprächsverlauf. Meine Antwort "
    "erscheint dort, sobald ich sie ausgesprochen habe. "
    f"{INTRO_MARKER_INPUT_VOICE} frei mit mir, ganz ohne Knopfdruck. Sobald Sie "
    "kurz innehalten, schicke ich Ihre Worte automatisch ab. Bleibt es länger still, "
    "melde ich mich noch einmal bei Ihnen. Und wenn ich einmal zu ausführlich werde, "
    "überspringen Sie mich einfach mit dem kleinen Knopf unter mir. "
    + _OUTRO_COMMON
)

WELCOME_MESSAGE_TEXT = (
    _INTRO_COMMON
    + f"{INTRO_MARKER_CHATLOG_TEXT} unseren Gesprächsverlauf. "
    f"{INTRO_MARKER_INPUT_TEXT} unten und senden Sie mit der Eingabetaste. "
    "Wenn Sie lieber frei sprechen möchten, wechseln Sie jederzeit in den "
    "Sprachmodus. Ihr Gesprächsverlauf bleibt dabei erhalten. "
    + _OUTRO_COMMON
)

# Small screens (phone, tablet) have no notes panel and, in voice mode, no
# transcript – so no "left/right" directions, but a hint to the desktop view.
WELCOME_MESSAGE_VOICE_COMPACT = (
    _INTRO_GREETING
    + f"{INTRO_MARKER_INPUT_VOICE} frei mit mir, ganz ohne Knopfdruck. Sobald Sie "
    "kurz innehalten, schicke ich Ihre Worte automatisch ab. Bleibt es länger still, "
    "melde ich mich noch einmal bei Ihnen. Ein kleiner Hinweis: Auf einem großen "
    "Bildschirm, zum Beispiel am Computer, zeige ich Ihnen zusätzlich unseren "
    "Gesprächsverlauf und alles, was ich mir notiere. Vor dem Absenden können Sie "
    "aber auch hier alle Angaben in Ruhe prüfen. "
    + _OUTRO_COMMON
)

WELCOME_MESSAGE_TEXT_COMPACT = (
    _INTRO_GREETING
    + f"{INTRO_MARKER_INPUT_TEXT} unten und senden Sie Ihre Nachricht ab. Ein kleiner "
    "Hinweis: Auf einem großen Bildschirm, zum Beispiel am Computer, sehen Sie "
    "zusätzlich neben dem Chat alles, was ich mir notiere. Vor dem Absenden können Sie aber auch hier alle Angaben in Ruhe prüfen. "
    "Wenn Sie lieber frei sprechen möchten, wechseln Sie jederzeit in den Sprachmodus. "
    + _OUTRO_COMMON
)

# --- Booking ---

FALLBACK_CUSTOMER_NAME = "Kunde"


def booking_confirmation(when: str, email: str) -> str:
    return (
        f"Sehr schön, Ihr kostenloser Termin mit unserem Küchenexperten am {when} ist fest "
        f"gebucht. Die Bestätigung ist gerade per E-Mail an {email} unterwegs. "
        "Wenn alles passt, schicken Sie Ihre Anfrage jetzt einfach über den "
        "Knopf Absenden ab."
    )


def rebook_failed(email: str) -> str:
    return (
        "Leider konnte ich die Terminbestätigung nicht automatisch an "
        f"{email} schicken. Könnten Sie die Adresse bitte noch einmal prüfen?"
    )


def rebook_done(email: str) -> str:
    return f"Ich habe die Terminbestätigung gerade noch einmal an {email} geschickt."


CANCEL_REASON_CONTACT_UPDATED = "Kontaktdaten aktualisiert"
CANCEL_REASON_EMAIL_UPDATED = "E-Mail-Adresse aktualisiert"

# --- API error details (HTTPException) ---

ERR_SESSION_NOT_FOUND = "Sitzung nicht gefunden"
ERR_SESSION_CLOSED = "Diese Sitzung ist bereits abgeschlossen"
ERR_SUBMIT_RUNNING = "Die Anfrage wird gerade übermittelt"
ERR_NAME_EMAIL_REQUIRED = "Für die Buchung werden Name und E-Mail-Adresse benötigt"
ERR_AVATAR_NOT_CONFIGURED = "Der Video-Avatar ist nicht eingerichtet"
ERR_AVATAR_FAILED = "Die Video-Verbindung konnte nicht aufgebaut werden"
ERR_INVALID_AUDIO = "Ungültige Audiodatei"
ERR_TRANSCRIPTION_FAILED = "Die Spracherkennung ist fehlgeschlagen"
ERR_EMPTY_TEXT = "Kein Text übergeben"
ERR_TTS_FAILED = "Die Sprachausgabe ist fehlgeschlagen"
ERR_REPLY_FAILED = "Clara konnte gerade nicht antworten. Bitte versuchen Sie es noch einmal"
ERR_MESSAGE_TOO_LONG = "Ihre Nachricht ist zu lang. Bitte fassen Sie sich etwas kürzer"
ERR_TOO_MANY_MESSAGES = (
    "Dieses Gespräch ist sehr lang geworden. Bitte buchen Sie jetzt Ihren Termin, "
    "oder starten Sie eine neue Anfrage."
)
ERR_SESSION_REQUIRED = "Bitte starten Sie zuerst ein Gespräch"
ERR_TEXT_TOO_LONG = "Der Text für die Sprachausgabe ist zu lang"
ERR_AUDIO_TOO_LARGE = "Die Sprachaufnahme ist zu lang. Bitte sprechen Sie in kürzeren Abschnitten"
ERR_RATE_LIMITED = (
    "Das waren gerade sehr viele Anfragen. Bitte warten Sie einen Moment "
    "und versuchen Sie es dann noch einmal."
)

# --- Cal.com errors (also paraphrased to the customer by the agent) ---

CAL_ERR_NOT_CONFIGURED = "Der Kalender ist nicht vollständig eingerichtet"
CAL_ERR_UNREACHABLE = "Der Kalender ist gerade nicht erreichbar"
CAL_ERR_DENIED = "Der Zugriff auf den Kalender wurde verweigert"
CAL_ERR_EVENT_NOT_FOUND = "Die Terminart wurde im Kalender nicht gefunden"
CAL_ERR_GENERIC = "Der Kalender konnte die Anfrage nicht verarbeiten"
CAL_ERR_EVENT_UNREADABLE = "Die Terminart konnte nicht gelesen werden"
CAL_ERR_SLOT_TAKEN = "Dieser Termin ist leider nicht mehr frei"
CAL_ERR_NOT_CONFIRMED = "Die Buchung wurde nicht bestätigt"
CAL_ERR_MISSING_UID = "Die Buchungsnummer fehlt"

# --- Summary / studio ---

SUMMARY_FALLBACK = (
    "Die automatische Zusammenfassung konnte nicht erstellt werden. "
    "Die erfassten Angaben oben sind vollständig."
)
FILENAME_FALLBACK = "unbekannt"
