export interface Message {
  role: "user" | "assistant" | "system";
  content: string;
  timestamp?: string;
  /** Pre-generated TTS audio (base64 PCM) delivered with the message */
  audioB64?: string;
}

export interface AppointmentPreference {
  preferred_days: string[];
  preferred_time: string | null;
  notes: string | null;
}

/** A slot confirmed in Cal.com — not a wish, an actual reservation */
export interface BookedAppointment {
  uid: string;
  start: string;
  end: string | null;
  attendee_email: string | null;
  meeting_url: string | null;
  display: string | null;
}

export interface CollectedData {
  name: string | null;
  contact_phone: string | null;
  contact_email: string | null;
  appointment: AppointmentPreference | null;
  booking: BookedAppointment | null;
  space_info: string | null;
  style_preference: string | null;
  special_wishes: string[];
  budget: string | null;
  appliance_wishes: string[];
  special_requirements: string | null;
}

export interface GuidedInputOption {
  label: string;
  value: string;
}

export interface GuidedInputs {
  topic: string;
  input_type: "chips" | "slider" | "slots";
  options: GuidedInputOption[];
  slider_config?: { min: number; max: number; step: number; unit: string };
  allow_multiple: boolean;
}

export interface SlotsResponse {
  /** Free start times grouped by ISO date: { "2026-08-06": ["2026-08-06T09:00:00+02:00"] } */
  slots: Record<string, string[]>;
  time_zone: string;
  duration_minutes: number | null;
}

export interface BookSlotResponse {
  booking: BookedAppointment;
  response: string;
  progress: number;
  collected_data: CollectedData;
  audio_b64?: string | null;
  guided_inputs?: GuidedInputs | null;
}

export interface ChatMessageResponse {
  response: string;
  progress: number;
  collected_data: CollectedData;
  guided_inputs: GuidedInputs | null;
  phase: string;
  audio_b64?: string | null;
}

/** One NDJSON line from POST /api/chat/message-stream. */
export type ChatStreamEvent =
  | { type: "sentence"; text: string; audio_b64: string | null }
  | ({ type: "done" } & ChatMessageResponse)
  | { type: "error"; status: number; detail: string };

export interface NewSessionResponse {
  session_id: string;
  welcome_message: string;
  audio_b64?: string | null;
  guided_inputs?: GuidedInputs | null;
}

export interface NudgeResponse {
  response: string;
  audio_b64?: string | null;
}

/** "voice" = free speech with avatar, "text" = plain chat */
export type ChatMode = "voice" | "text";

export interface SubmitResponse {
  success: boolean;
  summary_markdown: string;
  file_path: string;
  /** True only if the e-mail provider accepted the studio notification */
  studio_email_sent?: boolean;
}

export type ChatStatus = "idle" | "thinking" | "analyzing" | "processing" | "error";
