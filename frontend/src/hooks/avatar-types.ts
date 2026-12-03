export type AvatarStatus =
  | "inactive"
  | "loading"
  | "connected"
  | "speaking"
  | "disconnected"
  | "error";

export interface SpeechStream {
  /** Append base64 PCM (24 kHz, 16-bit mono) to the running utterance. */
  push: (audioB64: string) => void;
  /** No more audio follows — the utterance ends after the queued audio. */
  end: () => void;
}

export interface AvatarHandle {
  /** False when no avatar provider is configured (voice mode without video). */
  enabled: boolean;
  status: AvatarStatus;
  errorMessage: string | null;
  startAvatar: () => void;
  stopAvatar: () => void;
  speak: (text: string) => void;
  /** Play pre-generated base64 PCM audio instantly (no TTS round trip).
   *  onStarted fires the moment playback is actually dispatched to the avatar. */
  speakAudio: (audioB64: string, onStarted?: () => void) => void;
  /** Start one utterance and append audio segments while it is playing
   *  (sentence-by-sentence replies). Null when no avatar session exists. */
  beginSpeech: (onStarted?: () => void) => SpeechStream | null;
  interrupt: () => void;
  reconnect: () => void;
  bindVideo: (el: HTMLVideoElement | null) => void;
  notifyActivity: () => void;
}

/** Disconnect an idle avatar after this many ms (both providers bill or load a GPU). */
export const AVATAR_IDLE_MS =
  Number(process.env.NEXT_PUBLIC_AVATAR_IDLE_MS) > 0
    ? Number(process.env.NEXT_PUBLIC_AVATAR_IDLE_MS)
    : 5 * 60 * 1000;

export type AvatarProvider = "heygen" | "livetalking" | "none";

/** Inlined at build time. Unknown values fall back to HeyGen (the original setup). */
export const AVATAR_PROVIDER: AvatarProvider = (() => {
  const value = (process.env.NEXT_PUBLIC_AVATAR_PROVIDER || "").trim().toLowerCase();
  return value === "livetalking" || value === "none" ? value : "heygen";
})();
