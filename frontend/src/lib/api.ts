import type {
  BookSlotResponse,
  ChatMessageResponse,
  ChatStreamEvent,
  ChatMode,
  NewSessionResponse,
  NudgeResponse,
  SlotsResponse,
  SubmitResponse,
} from "@/types";
import { ERRORS } from "@/lib/texts";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8010";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

/**
 * The chat session currently on screen. Speech endpoints (TTS/STT) cost money
 * per call, so the backend only serves them for an existing session; the
 * avatar hook has no session of its own and reads it from here.
 */
let activeSessionId: string | null = null;

export function setActiveSession(sessionId: string | null): void {
  activeSessionId = sessionId;
}

/**
 * German text for an error shown to the customer. For limits and missing
 * sessions (403, 413, 429) the backend sends a German, customer-friendly
 * detail; everything else gets the caller's fallback.
 */
export function customerMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.status === 0) return ERRORS.serverUnreachable;
    if (err.status === 429) return err.message || ERRORS.rateLimited;
    if (err.status === 403 || err.status === 413) return err.message || fallback;
  }
  return fallback;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch {
    throw new ApiError(
      ERRORS.serverUnreachable,
      0
    );
  }

  if (!res.ok) {
    // Backend details are German; anything else (HTTP status text, 422
    // validation arrays) falls back to a German generic message.
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : null;
    throw new ApiError(detail || ERRORS.requestFailed, res.status);
  }
  return res.json();
}

export type TtsFormat = "pcm" | "mp3";

/** Below the `xl` breakpoint the notes sidebar (and on phones the voice
 *  transcript) is hidden, so Clara's welcome must not point at them. */
export function isCompactScreen(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return !window.matchMedia("(min-width: 1280px)").matches;
}

export async function createSession(
  ttsFormat?: TtsFormat,
  mode?: ChatMode
): Promise<NewSessionResponse> {
  return request<NewSessionResponse>("/api/chat/new-session", {
    method: "POST",
    body: JSON.stringify({
      tts_format: ttsFormat ?? null,
      mode: mode ?? null,
      compact: isCompactScreen(),
    }),
  });
}

export async function requestNudge(
  sessionId: string,
  ttsFormat?: TtsFormat
): Promise<NudgeResponse> {
  return request<NudgeResponse>("/api/chat/nudge", {
    method: "POST",
    body: JSON.stringify({
      session_id: sessionId,
      tts_format: ttsFormat ?? null,
    }),
  });
}

export async function sendMessage(
  sessionId: string,
  message: string,
  ttsFormat?: TtsFormat
): Promise<ChatMessageResponse> {
  return request<ChatMessageResponse>("/api/chat/message", {
    method: "POST",
    body: JSON.stringify({
      session_id: sessionId,
      message,
      tts_format: ttsFormat ?? null,
    }),
  });
}

const STREAM_IDLE_TIMEOUT_MS = 45_000;

/**
 * Like sendMessage, but Clara's reply arrives sentence by sentence (with its
 * speech) via `onSentence`, so playback can start before the reply is done.
 * Resolves with the final payload (same shape as sendMessage).
 */
export async function sendMessageStream(
  sessionId: string,
  message: string,
  ttsFormat: TtsFormat | undefined,
  onSentence: (text: string, audioB64: string | null) => void
): Promise<ChatMessageResponse> {
  // A stalled stream must not leave the customer on "thinking" with the mic
  // held: abort when no data arrives for this long.
  const controller = new AbortController();
  let idleTimer: ReturnType<typeof setTimeout> | null = null;
  const armIdle = () => {
    if (idleTimer) clearTimeout(idleTimer);
    idleTimer = setTimeout(() => controller.abort(), STREAM_IDLE_TIMEOUT_MS);
  };
  armIdle();

  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/chat/message-stream`, {
      signal: controller.signal,
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        message,
        tts_format: ttsFormat ?? null,
      }),
    });
  } catch {
    if (idleTimer) clearTimeout(idleTimer);
    throw new ApiError(ERRORS.serverUnreachable, 0);
  }

  if (!res.ok || !res.body) {
    if (idleTimer) clearTimeout(idleTimer);
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : null;
    throw new ApiError(detail || ERRORS.requestFailed, res.status);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const handle = (line: string): ChatMessageResponse | null => {
    if (!line.trim()) return null;
    const event = JSON.parse(line) as ChatStreamEvent;
    if (event.type === "sentence") {
      onSentence(event.text, event.audio_b64);
      return null;
    }
    if (event.type === "error") {
      throw new ApiError(event.detail || ERRORS.requestFailed, event.status);
    }
    const { type: _type, ...result } = event;
    void _type;
    return result;
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      armIdle();
      buffer += decoder.decode(value, { stream: !done });
      let newline: number;
      while ((newline = buffer.indexOf("\n")) >= 0) {
        const result = handle(buffer.slice(0, newline));
        buffer = buffer.slice(newline + 1);
        if (result) return result;
      }
      if (done) break;
    }
    const result = handle(buffer);
    if (result) return result;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    throw new ApiError(ERRORS.serverUnreachable, 0);
  } finally {
    if (idleTimer) clearTimeout(idleTimer);
    reader.cancel().catch(() => {});
  }
  // Stream ended without a final event (connection dropped mid-reply)
  throw new ApiError(ERRORS.serverUnreachable, 0);
}

function browserTimeZone(): string | undefined {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || undefined;
  } catch {
    return undefined;
  }
}

export async function fetchSlots(days = 14): Promise<SlotsResponse> {
  const params = new URLSearchParams({ days: String(days) });
  const tz = browserTimeZone();
  if (tz) params.set("time_zone", tz);
  return request<SlotsResponse>(`/api/chat/slots?${params.toString()}`);
}

export async function bookSlot(
  sessionId: string,
  start: string,
  ttsFormat?: TtsFormat,
  attendee?: { name?: string; email?: string }
): Promise<BookSlotResponse> {
  return request<BookSlotResponse>("/api/chat/book", {
    method: "POST",
    body: JSON.stringify({
      session_id: sessionId,
      start,
      name: attendee?.name ?? null,
      email: attendee?.email ?? null,
      time_zone: browserTimeZone() ?? null,
      tts_format: ttsFormat ?? null,
    }),
  });
}

export async function submitRequest(
  sessionId: string
): Promise<SubmitResponse> {
  return request<SubmitResponse>("/api/chat/submit", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId }),
  });
}

export async function transcribeAudio(audioBlob: Blob): Promise<string> {
  const formData = new FormData();
  const ext = audioBlob.type.includes("mp4") ? "mp4" : "webm";
  formData.append("audio", audioBlob, `recording.${ext}`);
  if (activeSessionId) formData.append("session_id", activeSessionId);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/chat/transcribe`, {
      method: "POST",
      body: formData,
    });
  } catch {
    throw new ApiError(ERRORS.serverUnreachable, 0);
  }

  if (!res.ok) {
    throw new ApiError(ERRORS.transcriptionFailed, res.status);
  }
  const data = await res.json();
  return data.text;
}

export async function fetchAvatarToken(): Promise<{
  session_token: string;
  session_id: string;
}> {
  return request("/api/chat/avatar-token", { method: "POST" });
}

export async function speakPcmBase64(text: string): Promise<string> {
  const data = await request<{ audio: string }>("/api/chat/speak-b64", {
    method: "POST",
    body: JSON.stringify({ text, session_id: activeSessionId }),
  });
  return data.audio;
}

export async function speakText(text: string): Promise<string> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/chat/speak`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, session_id: activeSessionId }),
    });
  } catch {
    throw new ApiError(ERRORS.serverUnreachable, 0);
  }

  if (!res.ok) {
    throw new ApiError(ERRORS.speechFailed, res.status);
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}
