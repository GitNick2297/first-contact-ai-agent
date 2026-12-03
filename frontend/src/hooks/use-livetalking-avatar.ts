"use client";

/**
 * LiveTalking (github.com/lipku/LiveTalking, Apache-2.0) as a self-hosted,
 * open-source real-time avatar. Not tested against a running LiveTalking
 * server yet — see docs/SETUP_OPEN_SOURCE.md.
 *
 * Protocol (LiveTalking server/routes.py):
 * - POST /offer {sdp, type} → {sdp, type, sessionid}; errors come back as
 *   HTTP 200 with {code: -1, msg} and no sdp.
 * - POST /humanaudio (multipart: sessionid, file) queues an audio file the
 *   avatar lip-syncs to; uploads play in order. The file is decoded with
 *   soundfile and resampled to 16 kHz, so a WAV header is required.
 * - POST /is_speaking {sessionid} → {code: 0, data: bool}
 * - POST /interrupt_talk {sessionid}
 * - A session ends when the browser closes the peer connection.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { speakPcmBase64 } from "@/lib/api";
import { AVATAR_IDLE_MS, type AvatarHandle, type SpeechStream } from "./avatar-types";

const LIVETALKING_URL = (
  process.env.NEXT_PUBLIC_LIVETALKING_URL || "http://localhost:8030"
).replace(/\/+$/, "");
// Empty = Google STUN, "none" = no STUN server (same network only)
const STUN_SETTING = (process.env.NEXT_PUBLIC_LIVETALKING_STUN || "").trim();
const STUN_URL =
  STUN_SETTING.toLowerCase() === "none" ? "" : STUN_SETTING || "stun:stun.l.google.com:19302";

// Backend speech audio: PCM 24 kHz, 16-bit mono (same format HeyGen receives)
const PCM_SAMPLE_RATE = 24_000;
const ICE_GATHER_TIMEOUT_MS = 5_000;
// Give up on a session that hasn't connected by then; voice falls back to browser playback
const CONNECT_TIMEOUT_MS = 20_000;
const REQUEST_TIMEOUT_MS = 15_000;
const SPEAKING_POLL_MS = 400;
// Give LiveTalking a moment to start on queued audio before polling for the end
const SPEAKING_GRACE_MS = 800;
const MAX_SPEAKING_WATCH_MS = 5 * 60 * 1000;

const ERR_UNREACHABLE = "Der Avatar-Server ist nicht erreichbar.";
const ERR_REJECTED = "Der Avatar-Server hat die Verbindung abgelehnt.";

interface LiveTalkingResponse {
  code?: number;
  msg?: string;
  data?: unknown;
  sdp?: string;
  type?: RTCSdpType;
  sessionid?: string;
}

function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}

/** Wrap raw 16-bit mono PCM (base64) in a WAV header so soundfile can decode it. */
export function pcmBase64ToWav(b64: string, sampleRate = PCM_SAMPLE_RATE): Blob {
  const binary = atob(b64);
  const dataLength = binary.length;
  const buffer = new ArrayBuffer(44 + dataLength);
  const view = new DataView(buffer);
  const writeAscii = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  writeAscii(0, "RIFF");
  view.setUint32(4, 36 + dataLength, true);
  writeAscii(8, "WAVE");
  writeAscii(12, "fmt ");
  view.setUint32(16, 16, true); // fmt chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  writeAscii(36, "data");
  view.setUint32(40, dataLength, true);
  const bytes = new Uint8Array(buffer, 44);
  for (let i = 0; i < dataLength; i++) bytes[i] = binary.charCodeAt(i);
  return new Blob([buffer], { type: "audio/wav" });
}

async function callLiveTalking(path: string, init: RequestInit): Promise<LiveTalkingResponse> {
  let res: Response;
  try {
    res = await fetch(`${LIVETALKING_URL}${path}`, {
      ...init,
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch {
    throw new Error(ERR_UNREACHABLE);
  }
  if (!res.ok) throw new Error(ERR_UNREACHABLE);
  const body = (await res.json().catch(() => ({}))) as LiveTalkingResponse;
  if (body.code === -1) {
    console.error(`[Avatar] LiveTalking ${path}:`, body.msg);
    throw new Error(ERR_REJECTED);
  }
  return body;
}

function postJson(path: string, payload: object): Promise<LiveTalkingResponse> {
  return callLiveTalking(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

/** Non-trickle ICE, as in LiveTalking's own client: send the offer once gathering is done. */
function waitForIceGathering(pc: RTCPeerConnection): Promise<void> {
  if (pc.iceGatheringState === "complete") return Promise.resolve();
  return new Promise((resolve) => {
    const done = () => {
      pc.removeEventListener("icegatheringstatechange", check);
      clearTimeout(timer);
      resolve();
    };
    const check = () => {
      if (pc.iceGatheringState === "complete") done();
    };
    // Proceed with the candidates gathered so far rather than hang forever
    const timer = setTimeout(done, ICE_GATHER_TIMEOUT_MS);
    pc.addEventListener("icegatheringstatechange", check);
  });
}

export function useLiveTalkingAvatar(): AvatarHandle {
  const videoElRef = useRef<HTMLVideoElement | null>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const sessionIdRef = useRef<string | null>(null);
  const idleCheckIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const lastActivityRef = useRef(0);
  const mountedRef = useRef(true);
  /** Monotonic sequence — bumping it cancels pending uploads and speaking watchers. */
  const speakSeqRef = useRef(0);
  /** True while LiveTalking may still be playing audio we sent. */
  const speakingRef = useRef(false);
  const connectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [status, setStatus] = useState<AvatarHandle["status"]>("inactive");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const attachStream = useCallback(() => {
    const el = videoElRef.current;
    const stream = streamRef.current;
    if (!el || !stream) return;
    if (el.srcObject !== stream) el.srcObject = stream;
    el.muted = false;
    if (el.paused) el.play().catch(() => {});
  }, []);

  const clearIdleCheck = useCallback(() => {
    if (idleCheckIntervalRef.current) {
      clearInterval(idleCheckIntervalRef.current);
      idleCheckIntervalRef.current = null;
    }
  }, []);

  const releaseSession = useCallback(() => {
    speakSeqRef.current++;
    speakingRef.current = false;
    clearIdleCheck();
    if (connectTimerRef.current) {
      clearTimeout(connectTimerRef.current);
      connectTimerRef.current = null;
    }
    sessionIdRef.current = null;
    const pc = pcRef.current;
    pcRef.current = null;
    if (pc) {
      pc.onconnectionstatechange = null;
      pc.ontrack = null;
      // Closing the peer connection is how LiveTalking ends the session
      pc.close();
    }
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    const el = videoElRef.current;
    if (el) {
      el.srcObject = null;
      el.muted = true;
    }
  }, [clearIdleCheck]);

  const notifyActivity = useCallback(() => {
    lastActivityRef.current = Date.now();
  }, []);

  const beginIdleWatcher = useCallback(() => {
    clearIdleCheck();
    lastActivityRef.current = Date.now();
    idleCheckIntervalRef.current = setInterval(() => {
      if (!sessionIdRef.current) return;
      if (Date.now() - lastActivityRef.current <= AVATAR_IDLE_MS) return;
      releaseSession();
      if (mountedRef.current) setStatus("inactive");
    }, 30_000);
  }, [clearIdleCheck, releaseSession]);

  const bindVideo = useCallback(
    (el: HTMLVideoElement | null) => {
      videoElRef.current = el;
      if (el) {
        el.muted = true;
        attachStream();
      }
    },
    [attachStream]
  );

  const startSessionInternal = useCallback(async () => {
    let pc: RTCPeerConnection | null = null;
    // A newer start or a stop replaced this attempt: leave everything to the newer one
    const superseded = () => pcRef.current !== pc;
    try {
      releaseSession();
      setStatus("loading");
      setErrorMessage(null);

      const conn = new RTCPeerConnection(
        STUN_URL ? { iceServers: [{ urls: STUN_URL }] } : undefined
      );
      pc = conn;
      pcRef.current = conn;
      const stream = new MediaStream();
      streamRef.current = stream;

      conn.addTransceiver("video", { direction: "recvonly" });
      conn.addTransceiver("audio", { direction: "recvonly" });
      conn.ontrack = (event) => {
        stream.addTrack(event.track);
        attachStream();
      };
      conn.onconnectionstatechange = () => {
        if (pcRef.current !== conn || !mountedRef.current) return;
        if (conn.connectionState === "connected") {
          if (connectTimerRef.current) {
            clearTimeout(connectTimerRef.current);
            connectTimerRef.current = null;
          }
          attachStream();
          setStatus((prev) => (prev === "loading" ? "connected" : prev));
        } else if (conn.connectionState === "failed" || conn.connectionState === "closed") {
          releaseSession();
          setStatus("disconnected");
        }
      };
      connectTimerRef.current = setTimeout(() => {
        connectTimerRef.current = null;
        if (pcRef.current !== conn || conn.connectionState === "connected") return;
        console.error("[Avatar] LiveTalking connect timeout");
        releaseSession();
        if (mountedRef.current) {
          setErrorMessage(ERR_UNREACHABLE);
          setStatus("error");
        }
      }, CONNECT_TIMEOUT_MS);

      await conn.setLocalDescription(await conn.createOffer());
      if (superseded()) return;
      await waitForIceGathering(conn);
      if (superseded()) return;
      const local = conn.localDescription;
      if (!local) throw new Error(ERR_REJECTED);

      const answer = await postJson("/offer", { sdp: local.sdp, type: local.type });
      if (superseded()) return;
      if (!answer.sdp || !answer.sessionid) throw new Error(ERR_REJECTED);
      sessionIdRef.current = answer.sessionid;
      await conn.setRemoteDescription({ sdp: answer.sdp, type: answer.type ?? "answer" });
      if (superseded()) return;

      notifyActivity();
      beginIdleWatcher();
    } catch (err: unknown) {
      if (superseded()) return;
      console.error("[Avatar] LiveTalking session failed:", err);
      releaseSession();
      if (mountedRef.current) {
        setErrorMessage((err as { message?: string } | null)?.message || ERR_UNREACHABLE);
        setStatus("error");
      }
    }
  }, [attachStream, beginIdleWatcher, notifyActivity, releaseSession]);

  const startAvatar = useCallback(() => {
    void startSessionInternal();
  }, [startSessionInternal]);

  const stopAvatar = useCallback(() => {
    releaseSession();
    if (mountedRef.current) setStatus("inactive");
  }, [releaseSession]);

  const reconnect = useCallback(() => {
    void startSessionInternal();
  }, [startSessionInternal]);

  useEffect(() => {
    mountedRef.current = true;
    window.addEventListener("pagehide", releaseSession);
    return () => {
      mountedRef.current = false;
      window.removeEventListener("pagehide", releaseSession);
      releaseSession();
    };
  }, [releaseSession]);

  const uploadAudio = useCallback(async (audioB64: string) => {
    const sessionId = sessionIdRef.current;
    if (!sessionId) return;
    const form = new FormData();
    form.append("sessionid", sessionId);
    form.append("file", pcmBase64ToWav(audioB64), "speech.wav");
    await callLiveTalking("/humanaudio", { method: "POST", body: form });
  }, []);

  /** Poll until LiveTalking has played all queued audio, then report "connected". */
  const watchSpeaking = useCallback(async (seq: number) => {
    await sleep(SPEAKING_GRACE_MS);
    const deadline = Date.now() + MAX_SPEAKING_WATCH_MS;
    while (speakSeqRef.current === seq && Date.now() < deadline) {
      const sessionId = sessionIdRef.current;
      if (!sessionId) return;
      try {
        const res = await postJson("/is_speaking", { sessionid: sessionId });
        if (res.data === false) break;
      } catch {
        break;
      }
      await sleep(SPEAKING_POLL_MS);
    }
    if (speakSeqRef.current === seq && mountedRef.current && sessionIdRef.current) {
      speakingRef.current = false;
      setStatus("connected");
    }
  }, []);

  const beginSpeech = useCallback(
    (onStarted?: () => void): SpeechStream | null => {
      const sessionId = sessionIdRef.current;
      if (!sessionId) return null;
      // Drop audio LiveTalking still has queued from the previous utterance
      if (speakingRef.current) {
        postJson("/interrupt_talk", { sessionid: sessionId }).catch(() => {});
      }
      const mySeq = ++speakSeqRef.current;
      const cancelled = () => speakSeqRef.current !== mySeq;
      let chain = Promise.resolve();
      let started = false;
      let ended = false;

      return {
        push: (audioB64: string) => {
          if (ended || !audioB64) return;
          // LiveTalking queues uploads in order; keep our uploads in order too
          chain = chain.then(async () => {
            if (cancelled()) return;
            try {
              await uploadAudio(audioB64);
            } catch (err) {
              console.error("[Avatar] LiveTalking audio upload failed:", err);
              // Never leave the caller waiting: it reveals the text and frees the mic here
              if (!started) {
                started = true;
                onStarted?.();
              }
              return;
            }
            if (cancelled()) {
              // Interrupted while this upload was in flight: stop it playing
              const sid = sessionIdRef.current;
              if (sid) postJson("/interrupt_talk", { sessionid: sid }).catch(() => {});
              return;
            }
            notifyActivity();
            speakingRef.current = true;
            if (!started) {
              started = true;
              if (mountedRef.current) setStatus("speaking");
              onStarted?.();
            }
          });
        },
        end: () => {
          ended = true;
          chain = chain.then(() => {
            if (started && !cancelled()) void watchSpeaking(mySeq);
          });
        },
      };
    },
    [notifyActivity, uploadAudio, watchSpeaking]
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
      if (!sessionIdRef.current) return;
      void (async () => {
        try {
          const audioB64 = await speakPcmBase64(text);
          if (sessionIdRef.current) speakAudio(audioB64);
        } catch (err) {
          console.error("[Avatar] speak pipeline failed:", err);
        }
      })();
    },
    [speakAudio]
  );

  const interrupt = useCallback(() => {
    speakSeqRef.current++;
    speakingRef.current = false;
    const sessionId = sessionIdRef.current;
    if (sessionId) {
      postJson("/interrupt_talk", { sessionid: sessionId }).catch(() => {});
      if (mountedRef.current) setStatus("connected");
    }
    notifyActivity();
  }, [notifyActivity]);

  return useMemo(
    () => ({
      enabled: true,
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
