"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { LiveAvatarSession } from "@heygen/liveavatar-web-sdk";
import { RoomEvent, type Room } from "livekit-client";
import { fetchAvatarToken, speakPcmBase64 } from "@/lib/api";

const HEYGEN_PARTICIPANT_ID = "heygen";

const IDLE_MS =
  Number(process.env.NEXT_PUBLIC_AVATAR_IDLE_MS) > 0
    ? Number(process.env.NEXT_PUBLIC_AVATAR_IDLE_MS)
    : 5 * 60 * 1000;

/* --- Paced audio delivery ---------------------------------------------------
 * The SDK's repeatAudio() splits the PCM into ~15ms chunks and sends ALL of
 * them in one synchronous loop — a megabyte-scale websocket burst per reply.
 * That burst competes with the WebRTC downlink (avatar video/audio) and causes
 * sporadic mid-sentence dropouts. We send through the same wire protocol, but
 * paced: an immediate prime so playback starts instantly, then ~3× realtime
 * with backpressure checks, so the connection never chokes. */

// PCM 24 kHz, 16-bit mono = 48 000 bytes/s → base64 inflates by 4/3
const PCM_B64_CHARS_PER_SEC = 64_000;
// Same chunk size the SDK uses (960 b64 chars ≈ 15 ms audio, base64-aligned)
const AUDIO_CHUNK_B64 = 960;
// Audio sent immediately so the avatar starts speaking without delay
const PRIME_MS = 2_500;
const PACE_TICK_MS = 100;
// Per tick send 3× the realtime amount → buffer stays ahead, no burst
const PACE_FACTOR = 3;
const MAX_WS_BUFFER_BYTES = 256 * 1024;
// HeyGen rejects commands right after connect; wait/retry window
const READY_GRACE_MS = 1200;
const OPEN_RETRY_MS = 400;
const OPEN_RETRIES = 10;

function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}

/** Same event-id format the SDK generates internally. */
function generateEventId(): string {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

function getSessionSocket(session: unknown): WebSocket | null {
  const ws = (session as { _sessionEventSocket?: WebSocket })
    ._sessionEventSocket;
  return ws && ws.readyState === WebSocket.OPEN ? ws : null;
}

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
  status: AvatarStatus;
  errorMessage: string | null;
  startAvatar: () => void;
  stopAvatar: () => void;
  speak: (text: string) => void;
  /** Play pre-generated base64 PCM audio instantly (no TTS round trip).
   *  onStarted fires the moment playback is actually dispatched to HeyGen. */
  speakAudio: (audioB64: string, onStarted?: () => void) => void;
  /** Start one utterance and append audio segments while it is playing
   *  (sentence-by-sentence replies). Null when no avatar session exists. */
  beginSpeech: (onStarted?: () => void) => SpeechStream | null;
  interrupt: () => void;
  reconnect: () => void;
  bindVideo: (el: HTMLVideoElement | null) => void;
  notifyActivity: () => void;
}

function attachHeygenTracksToElement(room: Room, el: HTMLVideoElement): boolean {
  let hasVideo = false;
  for (const participant of room.remoteParticipants.values()) {
    if (participant.identity !== HEYGEN_PARTICIPANT_ID) continue;
    participant.trackPublications.forEach((publication) => {
      const track = publication.track;
      if (!track) return;
      // Idempotent: re-attaching a live track resets the media element and
      // causes audible glitches mid-playback.
      if (!track.attachedElements.includes(el)) track.attach(el);
      if (track.kind === "video") hasVideo = true;
    });
  }
  el.muted = false;
  if (el.paused) el.play().catch(() => {});
  return hasVideo;
}

export function useAvatar(): AvatarHandle {
  const videoElRef = useRef<HTMLVideoElement | null>(null);
  const sessionRef = useRef<LiveAvatarSession | null>(null);
  const detachRoomListenerRef = useRef<(() => void) | null>(null);
  const videoRetryIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const idleCheckIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const lastActivityRef = useRef(0);

  const [status, setStatus] = useState<AvatarStatus>("inactive");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const mountedRef = useRef(true);
  const sawVideoRef = useRef(false);
  /** Timestamp of the first video frame — HeyGen needs a moment after this
   *  before repeatAudio is reliably accepted. */
  const connectedAtRef = useRef(0);
  /** Monotonic sequence — bumping it cancels any in-flight paced delivery. */
  const speakSeqRef = useRef(0);

  const clearVideoRetry = useCallback(() => {
    if (videoRetryIntervalRef.current) {
      clearInterval(videoRetryIntervalRef.current);
      videoRetryIntervalRef.current = null;
    }
  }, []);

  const clearIdleCheck = useCallback(() => {
    if (idleCheckIntervalRef.current) {
      clearInterval(idleCheckIntervalRef.current);
      idleCheckIntervalRef.current = null;
    }
  }, []);

  const releaseMediaSession = useCallback(() => {
    speakSeqRef.current++; // cancel any in-flight paced audio delivery
    clearVideoRetry();
    clearIdleCheck();
    detachRoomListenerRef.current?.();
    detachRoomListenerRef.current = null;
    const s = sessionRef.current;
    if (s) {
      void s.stop().catch(() => {});
      sessionRef.current = null;
    }
  }, [clearIdleCheck, clearVideoRetry]);

  const notifyActivity = useCallback(() => {
    lastActivityRef.current = Date.now();
  }, []);

  const beginIdleWatcher = useCallback(() => {
    clearIdleCheck();
    lastActivityRef.current = Date.now();
    idleCheckIntervalRef.current = setInterval(() => {
      if (!sessionRef.current) return;
      if (Date.now() - lastActivityRef.current <= IDLE_MS) return;
      releaseMediaSession();
      if (mountedRef.current) {
        sawVideoRef.current = false;
        setStatus("inactive");
      }
    }, 30_000);
  }, [clearIdleCheck, releaseMediaSession]);

  const syncMediaFromRoom = useCallback(() => {
    const session = sessionRef.current;
    const el = videoElRef.current;
    if (!session || !el) return;
    const room = (session as unknown as { room?: Room }).room;
    if (!room || room.state !== "connected") return;

    const hasVideo = attachHeygenTracksToElement(room, el);
    if (hasVideo && mountedRef.current && !sawVideoRef.current) {
      sawVideoRef.current = true;
      connectedAtRef.current = Date.now();
      setStatus((prev) =>
        prev === "loading" || prev === "disconnected" ? "connected" : prev
      );
    }
  }, []);

  const bindVideo = useCallback(
    (el: HTMLVideoElement | null) => {
      videoElRef.current = el;
      if (el) {
        el.muted = true;
        syncMediaFromRoom();
      }
    },
    [syncMediaFromRoom]
  );

  const startSessionInternal = useCallback(async () => {
    try {
      setStatus("loading");
      setErrorMessage(null);
      sawVideoRef.current = false;
      releaseMediaSession();

      const mod = await import("@heygen/liveavatar-web-sdk");
      const LiveAvatarSession = mod.LiveAvatarSession;
      const SessionEvent = mod.SessionEvent;
      const AgentEventsEnum = mod.AgentEventsEnum;

      const { session_token } = await fetchAvatarToken();

      const session = new LiveAvatarSession(session_token, {
        voiceChat: false,
      });
      sessionRef.current = session;

      session.on(SessionEvent.SESSION_STREAM_READY, () => {
        syncMediaFromRoom();
      });

      session.on(AgentEventsEnum.AVATAR_SPEAK_STARTED, () => {
        if (mountedRef.current) setStatus("speaking");
      });

      session.on(AgentEventsEnum.AVATAR_SPEAK_ENDED, () => {
        if (mountedRef.current) setStatus("connected");
      });

      session.on(SessionEvent.SESSION_DISCONNECTED, () => {
        clearIdleCheck();
        clearVideoRetry();
        detachRoomListenerRef.current?.();
        detachRoomListenerRef.current = null;
        sessionRef.current = null;
        if (mountedRef.current) {
          sawVideoRef.current = false;
          setStatus("disconnected");
        }
      });

      await session.start();

      const room = (session as unknown as { room: Room }).room;
      const onTrack = () => syncMediaFromRoom();
      room.on(RoomEvent.TrackSubscribed, onTrack);
      detachRoomListenerRef.current = () => {
        room.off(RoomEvent.TrackSubscribed, onTrack);
      };

      syncMediaFromRoom();

      let retries = 0;
      videoRetryIntervalRef.current = setInterval(() => {
        retries++;
        if (!mountedRef.current || sawVideoRef.current || retries > 40) {
          clearVideoRetry();
          return;
        }
        syncMediaFromRoom();
      }, 250);

      notifyActivity();
      beginIdleWatcher();
    } catch (err: unknown) {
      console.error("[Avatar] Session failed:", err);
      releaseMediaSession();
      if (mountedRef.current) {
        setErrorMessage(
          (err as { message?: string } | null)?.message || "Unbekannter Fehler"
        );
        setStatus("error");
      }
    }
  }, [
    beginIdleWatcher,
    clearIdleCheck,
    clearVideoRetry,
    notifyActivity,
    releaseMediaSession,
    syncMediaFromRoom,
  ]);

  const startAvatar = useCallback(() => {
    void startSessionInternal();
  }, [startSessionInternal]);

  const stopAvatar = useCallback(() => {
    releaseMediaSession();
    if (mountedRef.current) {
      sawVideoRef.current = false;
      setStatus("inactive");
    }
    const el = videoElRef.current;
    if (el) el.muted = true;
  }, [releaseMediaSession]);

  useEffect(() => {
    mountedRef.current = true;
    const onLeave = () => {
      releaseMediaSession();
    };
    window.addEventListener("pagehide", onLeave);
    return () => {
      mountedRef.current = false;
      window.removeEventListener("pagehide", onLeave);
      onLeave();
    };
  }, [releaseMediaSession]);

  /**
   * Open one avatar utterance that audio can be appended to while it plays.
   * Every pushed segment (one per sentence) goes out under the same event id,
   * so HeyGen speaks them as one continuous turn. Delivery is primed (instant
   * start, and again whenever the buffer runs low between sentences) and then
   * paced ahead of realtime with backpressure checks.
   */
  const beginSpeech = useCallback(
    (onStarted?: () => void): SpeechStream | null => {
      if (!sessionRef.current) return null;
      const mySeq = ++speakSeqRef.current;

      const segments: string[] = [];
      let ended = false;
      let wake: (() => void) | null = null;
      const notify = () => {
        const w = wake;
        wake = null;
        w?.();
      };
      const waitForWork = (ms: number) =>
        new Promise<void>((resolve) => {
          const t = setTimeout(() => {
            wake = null;
            resolve();
          }, ms);
          wake = () => {
            clearTimeout(t);
            resolve();
          };
        });
      const cancelled = () =>
        speakSeqRef.current !== mySeq || !sessionRef.current;

      let started = false;
      const markStarted = () => {
        syncMediaFromRoom();
        notifyActivity();
        if (!started) {
          started = true;
          onStarted?.();
        }
      };

      void (async () => {
        // Grace period right after connect (HeyGen drops early commands)
        const sinceConnect = Date.now() - connectedAtRef.current;
        if (connectedAtRef.current > 0 && sinceConnect < READY_GRACE_MS) {
          await sleep(READY_GRACE_MS - sinceConnect);
          if (cancelled()) return;
        }

        // Wait for the session websocket to be open
        let ws: WebSocket | null = null;
        for (let i = 0; i <= OPEN_RETRIES; i++) {
          if (cancelled()) return;
          ws = getSessionSocket(sessionRef.current);
          if (ws) break;
          await sleep(OPEN_RETRY_MS);
        }

        if (!ws) {
          // Data-channel mode (no websocket): SDK path, one call per segment
          while (!cancelled()) {
            const seg = segments.shift();
            if (seg) {
              try {
                sessionRef.current?.repeatAudio(seg);
                markStarted();
              } catch (err) {
                console.error("[Avatar] speakAudio failed:", err);
                return;
              }
              continue;
            }
            if (ended) return;
            await waitForWork(PACE_TICK_MS);
          }
          return;
        }

        const eventId = generateEventId();
        const charsPerTick =
          Math.ceil(
            ((PACE_TICK_MS / 1000) * PACE_FACTOR * PCM_B64_CHARS_PER_SEC) /
              AUDIO_CHUNK_B64
          ) * AUDIO_CHUNK_B64;
        // Estimated moment HeyGen's playback buffer runs dry
        let dryAt = 0;
        let segIdx = 0;
        let offset = 0;

        /** Send up to `budget` chars from the queue; returns chars sent. */
        const sendUpTo = (budget: number): number => {
          let sentChars = 0;
          while (sentChars < budget && segIdx < segments.length) {
            const seg = segments[segIdx];
            const end = Math.min(offset + AUDIO_CHUNK_B64, seg.length);
            ws!.send(
              JSON.stringify({
                type: "agent.speak",
                event_id: eventId,
                audio: seg.slice(offset, end),
              })
            );
            sentChars += end - offset;
            offset = end;
            if (offset >= seg.length) {
              segIdx++;
              offset = 0;
            }
          }
          if (sentChars > 0) {
            const now = performance.now();
            dryAt =
              Math.max(dryAt, now) + (sentChars / PCM_B64_CHARS_PER_SEC) * 1000;
          }
          return sentChars;
        };

        while (true) {
          if (cancelled() || ws.readyState !== WebSocket.OPEN) return;
          const pending = segIdx < segments.length;
          if (pending) {
            const bufferedMs = Math.max(0, dryAt - performance.now());
            if (bufferedMs < PRIME_MS) {
              // 1) Prime: instant, gap-free start (also after a sentence gap)
              const primeChars =
                Math.ceil(
                  (((PRIME_MS - bufferedMs) / 1000) * PCM_B64_CHARS_PER_SEC) /
                    AUDIO_CHUNK_B64
                ) * AUDIO_CHUNK_B64;
              if (sendUpTo(primeChars) > 0) markStarted();
            } else if (ws.bufferedAmount <= MAX_WS_BUFFER_BYTES) {
              // 2) Pace the rest ahead of realtime
              if (sendUpTo(charsPerTick) > 0) notifyActivity();
            }
            await sleep(PACE_TICK_MS);
            continue;
          }
          if (ended) break;
          await waitForWork(PACE_TICK_MS);
        }

        if (started && ws.readyState === WebSocket.OPEN && !cancelled()) {
          ws.send(JSON.stringify({ type: "agent.speak_end", event_id: eventId }));
        }
      })();

      return {
        push: (audioB64: string) => {
          if (ended || !audioB64) return;
          segments.push(audioB64);
          notify();
        },
        end: () => {
          ended = true;
          notify();
        },
      };
    },
    [notifyActivity, syncMediaFromRoom]
  );

  const speakAudio = useCallback(
    (audioB64: string, onStarted?: () => void) => {
      const speech = beginSpeech(onStarted);
      if (!speech) return;
      speech.push(audioB64);
      speech.end();
    },
    [beginSpeech]
  );

  const speak = useCallback(
    (text: string) => {
      if (!sessionRef.current) return;

      (async () => {
        try {
          const audioB64 = await speakPcmBase64(text);
          if (sessionRef.current) speakAudio(audioB64);
        } catch (err) {
          console.error("[Avatar] speak pipeline failed:", err);
        }
      })();
    },
    [speakAudio]
  );

  const interrupt = useCallback(() => {
    speakSeqRef.current++; // cancel any in-flight paced delivery
    if (sessionRef.current) {
      try {
        sessionRef.current.interrupt();
      } catch {
        /* ignore */
      }
    }
    notifyActivity();
  }, [notifyActivity]);

  const reconnect = useCallback(() => {
    releaseMediaSession();
    if (mountedRef.current) {
      sawVideoRef.current = false;
    }
    void startSessionInternal();
  }, [releaseMediaSession, startSessionInternal]);

  // A stable handle lets the video subtree skip re-rendering whenever some
  // unrelated chat state changes — re-renders around a live <video> are costly.
  return useMemo(
    () => ({
      status,
      errorMessage,
      startAvatar,
      stopAvatar,
      speak,
      speakAudio,
      beginSpeech,
      interrupt,
      reconnect,
      bindVideo,
      notifyActivity,
    }),
    [
      status,
      errorMessage,
      startAvatar,
      stopAvatar,
      speak,
      speakAudio,
      beginSpeech,
      interrupt,
      reconnect,
      bindVideo,
      notifyActivity,
    ]
  );
}
