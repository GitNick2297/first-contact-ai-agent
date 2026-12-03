import { AVATAR_PROVIDER } from "@/hooks/avatar-types";

/** German UI texts used in more than one place. One-off texts stay in their component. */

export const BRAND = {
  name: "Küchenstudio",
  tagline: "Ihr Termin mit unseren Küchenexperten",
  consultant: "Clara",
} as const;

/** Labels for CollectedData fields (sidebar, review dialog, missing badges). */
export const FIELD_LABELS = {
  name: "Name",
  space: "Raum",
  style: "Stil",
  wishes: "Wünsche",
  budget: "Budget",
  appointment: "Termin",
  email: "E-Mail",
} as const;

export const SECTION_TITLES = {
  kitchen: "Küchenplanung",
  appointmentContact: "Termin & Kontakt",
} as const;

export const BOOKED_BADGE = "Verbindlich gebucht";

export const ACTIONS = {
  submit: "Absenden",
  submitRequest: "Anfrage absenden",
  submitting: "Wird gesendet …",
  back: "Zurück",
  newRequest: "Neue Anfrage",
  skip: "Überspringen",
} as const;

export const ERRORS = {
  serverUnreachable: "Der Server ist gerade nicht erreichbar.",
  generic: "Entschuldigung, da ist etwas schiefgelaufen. Bitte versuchen Sie es noch einmal.",
  noConnection: "Es konnte keine Verbindung zum Server hergestellt werden.",
  requestFailed: "Die Anfrage ist fehlgeschlagen.",
  transcriptionFailed: "Die Spracherkennung ist fehlgeschlagen.",
  speechFailed: "Die Sprachausgabe ist fehlgeschlagen.",
  rateLimited:
    "Das waren gerade sehr viele Anfragen. Bitte warten Sie einen Moment und versuchen Sie es dann noch einmal.",
} as const;

/**
 * Phrases inside Clara's welcome text that start the intro highlight tour.
 * Must match backend/app/texts.py (INTRO_MARKER_*) — change both together.
 */
export const INTRO_MARKERS = {
  sidebar: ["Rechts sehen Sie"],
  chatlog: ["Links finden Sie", "In der Mitte finden Sie"],
  input: ["Sprechen Sie einfach", "Schreiben Sie mir einfach"],
  end: ["Und jetzt zu Ihnen"],
} as const;

/** Legal links (company website). Set NEXT_PUBLIC_IMPRINT_URL / NEXT_PUBLIC_PRIVACY_URL at build time. */
export const LEGAL = {
  imprintLabel: "Impressum",
  privacyLabel: "Datenschutz",
  imprintUrl: process.env.NEXT_PUBLIC_IMPRINT_URL || "",
  privacyUrl: process.env.NEXT_PUBLIC_PRIVACY_URL || "",
  /** Shown before the customer picks voice mode (mic + avatar). Not legal advice — review before go-live. */
  voiceNotice:
    "Hinweis zum Sprachmodus: Ihr Mikrofon wird erst aktiviert, wenn Sie den Sprachmodus wählen. " +
    (AVATAR_PROVIDER === "heygen"
      ? "Ihre Sprache wird zur Texterkennung an OpenAI übertragen, Claras Video kommt vom Dienst LiveAvatar (HeyGen, USA). "
      : "Ihre Sprache wird zur Texterkennung auf unseren eigenen Servern verarbeitet. ") +
    "Mit der Wahl des Sprachmodus stimmen Sie dieser Verarbeitung zu. " +
    "Der Chatmodus funktioniert ohne Sprach- und Videoverarbeitung.",
  bookingNotice:
    "Name und E-Mail werden für die Terminbuchung an unseren Kalenderdienst Cal.com übermittelt.",
} as const;
