"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { openMicStream } from "@/lib/mic";

export type VoiceState =
  | "off"
  | "starting"
  | "listening"
  | "speaking"
  | "processing"
  | "paused"
  | "denied"
  | "error";

interface VoiceCaptureOptions {
  /** Voice mode is on — hold the microphone stream open */
  enabled: boolean;
  /** Clara is thinking or talking — don't record (also prevents echo capture) */
  paused: boolean;
  onUtterance: (text: string) => void;
  /** Fired when the customer stays silent for a full nudge interval */
  onSilenceNudge: () => void;
  /** Speech pause after which the utterance is sent automatically */
  silenceMs?: number;
  /** Total silence (no speech at all) before Clara asks again */
  nudgeMs?: number;
  maxNudges?: number;
}

const TICK_MS = 80;
/** RMS above this counts as voice — tuned for a laptop mic in a quiet room */
const VOICE_THRESHOLD = 0.022;
/** Ignore coughs, clicks and door noise */
const MIN_SPEECH_MS = 280;
/** Brief settle so Clara's last syllable is not captured as the customer */
const RESUME_DELAY_MS = 450;
/** Below this a recording carries no usable audio */
const MIN_BLOB_BYTES = 800;
/** Speech pause that ends the customer's turn (env override for tuning) */
const DEFAULT_SILENCE_MS =
  Number(process.env.NEXT_PUBLIC_VOICE_SILENCE_MS) > 0
    ? Number(process.env.NEXT_PUBLIC_VOICE_SILENCE_MS)
    : 1000;
/** Mic lost (device unplugged / iPhone disconnected): reopen after this settle */
const REBUILD_DEBOUNCE_MS = 300;
/** Give up after this many reopen attempts within the window */
const MAX_REBUILDS = 3;
const REBUILD_WINDOW_MS = 10_000;

function getPreferredMimeType(): string {
  if (typeof MediaRecorder === "undefined") return "";
  const types = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/mp4",
    "audio/ogg;codecs=opus",
  ];
  return types.find((t) => MediaRecorder.isTypeSupported(t)) || "";
}

export function useVoiceCapture({
  enabled,
  paused,
  onUtterance,
  onSilenceNudge,
  silenceMs = DEFAULT_SILENCE_MS,
  nudgeMs = 14000,
  maxNudges = 2,
}: VoiceCaptureOptions) {
  const [voiceState, setVoiceState] = useState<VoiceState>("off");
  const [ready, setReady] = useState(false);
  /** Bumped to tear down and reopen the mic pipeline (device lost/changed) */
  const [pipelineGen, setPipelineGen] = useState(0);
  const rebuildTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const rebuildTimesRef = useRef<number[]>([]);

  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const bufferRef = useRef<Uint8Array<ArrayBuffer> | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const tickRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const discardRef = useRef(false);
  const cycleIdRef = useRef(0);
  const aliveRef = useRef(false);
  const pausedRef = useRef(paused);
  const startCycleRef = useRef<(() => void) | null>(null);

  const speechStartedRef = useRef(false);
  const voicedMsRef = useRef(0);
  const lastVoiceAtRef = useRef(0);
  const cycleStartRef = useRef(0);
  const nudgeCountRef = useRef(0);
  const silenceMsRef = useRef(silenceMs);
  const nudgeMsRef = useRef(nudgeMs);
  silenceMsRef.current = silenceMs;
  nudgeMsRef.current = nudgeMs;

  // Parent callbacks change every render — keep them out of effect deps.
  const onUtteranceRef = useRef(onUtterance);
  const onSilenceNudgeRef = useRef(onSilenceNudge);
  useEffect(() => {
    onUtteranceRef.current = onUtterance;
    onSilenceNudgeRef.current = onSilenceNudge;
  }, [onUtterance, onSilenceNudge]);

  useEffect(() => {
    pausedRef.current = paused;
  }, [paused]);

  const isSupported =
    typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices !== "undefined" &&
    typeof MediaRecorder !== "undefined";

  /** The mic went away (e.g. iPhone disconnected): reopen it instead of
   *  staying dead until a page reload. */
  const requestRebuild = useCallback(() => {
    if (rebuildTimerRef.current) return;
    rebuildTimerRef.current = setTimeout(() => {
      rebuildTimerRef.current = null;
      const now = Date.now();
      const windowStart = now - REBUILD_WINDOW_MS;
      const recent = rebuildTimesRef.current.filter((t) => t >= windowStart);
      if (recent.length >= MAX_REBUILDS) {
        rebuildTimesRef.current = recent;
        setVoiceState("error");
        return;
      }
      rebuildTimesRef.current = [...recent, now];
      setPipelineGen((g) => g + 1);
    }, REBUILD_DEBOUNCE_MS);
  }, []);

  useEffect(
    () => () => {
      if (rebuildTimerRef.current) clearTimeout(rebuildTimerRef.current);
    },
    []
  );

  const stopTicker = useCallback(() => {
    if (tickRef.current) {
      clearInterval(tickRef.current);
      tickRef.current = null;
    }
  }, []);

  /** Stop the current recording. `send=false` throws the audio away. */
  const finalize = useCallback(
    (send: boolean) => {
      stopTicker();
      discardRef.current = !send;
      const recorder = recorderRef.current;
      recorderRef.current = null;
      if (recorder && recorder.state === "recording") {
        try {
          recorder.stop();
        } catch {
          /* already stopped */
        }
      }
    },
    [stopTicker]
  );

  const ensureAudioRunning = useCallback(async () => {
    const ctx = audioCtxRef.current;
    if (!ctx) return;
    if (ctx.state === "suspended") {
      try {
        await ctx.resume();
      } catch {
        /* ignore — startCycle still tries */
      }
    }
  }, []);

  const startCycle = useCallback(() => {
    if (pausedRef.current || !aliveRef.current) return;

    const stream = streamRef.current;
    if (!stream || !analyserRef.current || !bufferRef.current) return;

    // A previous cycle may still be tearing down — drop it cleanly first.
    if (recorderRef.current) {
      finalize(false);
    }

    const track = stream.getAudioTracks()[0];
    if (!track || track.readyState !== "live") {
      requestRebuild();
      return;
    }
    if (!track.enabled) track.enabled = true;

    const mimeType = getPreferredMimeType();
    let recorder: MediaRecorder;
    try {
      recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    } catch {
      setVoiceState("error");
      return;
    }

    const cycleId = ++cycleIdRef.current;
    chunksRef.current = [];
    discardRef.current = false;

    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunksRef.current.push(e.data);
    };

    recorder.onstop = async () => {
      // Stale stop from a superseded recorder — ignore completely.
      if (cycleId !== cycleIdRef.current || !aliveRef.current) return;

      const blob = new Blob(chunksRef.current, {
        type: recorder.mimeType || "audio/webm",
      });
      chunksRef.current = [];

      if (discardRef.current || blob.size < MIN_BLOB_BYTES) {
        // If we're still supposed to listen, reopen immediately.
        if (!pausedRef.current && aliveRef.current) startCycleRef.current?.();
        return;
      }

      setVoiceState("processing");
      try {
        const { transcribeAudio } = await import("@/lib/api");
        const text = await transcribeAudio(blob);
        if (cycleId !== cycleIdRef.current || !aliveRef.current) return;
        if (text.trim()) {
          nudgeCountRef.current = 0;
          onUtteranceRef.current(text.trim());
          return;
        }
      } catch {
        /* fall through and simply listen again */
      }

      if (!pausedRef.current && aliveRef.current) startCycleRef.current?.();
    };

    try {
      recorder.start(250);
    } catch {
      setVoiceState("error");
      return;
    }
    recorderRef.current = recorder;

    speechStartedRef.current = false;
    voicedMsRef.current = 0;
    lastVoiceAtRef.current = 0;
    cycleStartRef.current = performance.now();
    setVoiceState("listening");

    stopTicker();
    tickRef.current = setInterval(() => {
      if (pausedRef.current) return;
      const analyser = analyserRef.current;
      const buf = bufferRef.current;
      if (!analyser || !buf) return;

      analyser.getByteTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) {
        const v = (buf[i] - 128) / 128;
        sum += v * v;
      }
      const rms = Math.sqrt(sum / buf.length);
      const now = performance.now();

      if (rms > VOICE_THRESHOLD) {
        voicedMsRef.current += TICK_MS;
        lastVoiceAtRef.current = now;
        if (!speechStartedRef.current && voicedMsRef.current >= MIN_SPEECH_MS) {
          speechStartedRef.current = true;
          setVoiceState("speaking");
        }
        return;
      }

      if (speechStartedRef.current) {
        if (now - lastVoiceAtRef.current >= silenceMsRef.current) finalize(true);
        return;
      }

      if (now - cycleStartRef.current >= nudgeMsRef.current) {
        if (nudgeCountRef.current < maxNudges) {
          nudgeCountRef.current++;
          finalize(false);
          onSilenceNudgeRef.current();
        } else {
          cycleStartRef.current = now;
        }
      }
    }, TICK_MS);
  }, [finalize, maxNudges, requestRebuild, stopTicker]);

  useEffect(() => {
    startCycleRef.current = startCycle;
  }, [startCycle]);

  // Hold the microphone open for as long as voice mode is active.
  useEffect(() => {
    if (!enabled) return;
    if (!isSupported) {
      setVoiceState("error");
      return;
    }

    let cancelled = false;
    let detachDeviceWatch: (() => void) | null = null;
    setVoiceState("starting");
    setReady(false);
    aliveRef.current = false;

    (async () => {
      try {
        const stream = await openMicStream();
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;

        // Unplugged / disconnected device: the track ends and never recovers
        const track = stream.getAudioTracks()[0];
        const onLost = () => {
          if (!cancelled) requestRebuild();
        };
        const onDeviceChange = async () => {
          if (cancelled || !track) return;
          if (track.readyState !== "live") return onLost();
          try {
            const devices = await navigator.mediaDevices.enumerateDevices();
            const id = track.getSettings().deviceId;
            if (id && !devices.some((d) => d.deviceId === id)) onLost();
          } catch {
            /* keep the current mic */
          }
        };
        track?.addEventListener("ended", onLost);
        navigator.mediaDevices.addEventListener?.("devicechange", onDeviceChange);
        detachDeviceWatch = () => {
          track?.removeEventListener("ended", onLost);
          navigator.mediaDevices.removeEventListener?.(
            "devicechange",
            onDeviceChange
          );
        };

        const AudioCtx =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext })
            .webkitAudioContext;
        const ctx = new AudioCtx();
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        ctx.createMediaStreamSource(stream).connect(analyser);

        audioCtxRef.current = ctx;
        analyserRef.current = analyser;
        bufferRef.current = new Uint8Array(new ArrayBuffer(analyser.fftSize));
        nudgeCountRef.current = 0;

        if (ctx.state === "suspended") {
          try {
            await ctx.resume();
          } catch {
            /* click-to-start browsers may still resume on first user gesture */
          }
        }

        if (cancelled) return;
        aliveRef.current = true;
        setVoiceState("paused");
        setReady(true);
      } catch (err) {
        if (cancelled) return;
        const denied =
          err instanceof DOMException &&
          (err.name === "NotAllowedError" || err.name === "SecurityError");
        setVoiceState(denied ? "denied" : "error");
      }
    })();

    return () => {
      cancelled = true;
      detachDeviceWatch?.();
      aliveRef.current = false;
      setReady(false);
      stopTicker();
      discardRef.current = true;
      const recorder = recorderRef.current;
      recorderRef.current = null;
      if (recorder && recorder.state === "recording") {
        try {
          recorder.stop();
        } catch {
          /* ignore */
        }
      }
      void audioCtxRef.current?.close().catch(() => {});
      audioCtxRef.current = null;
      analyserRef.current = null;
      bufferRef.current = null;
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
      setVoiceState("off");
    };
  }, [enabled, isSupported, stopTicker, requestRebuild, pipelineGen]);

  // Only start/stop MediaRecorder around Clara's turn. Keep the mic track and
  // AudioContext alive — disabling/suspending them was the main cause of
  // "mic dead after the next question" on Chrome/Safari.
  useEffect(() => {
    if (!ready) return;

    if (paused) {
      finalize(false);
      setVoiceState("paused");
      return;
    }

    let cancelled = false;
    const handle = setTimeout(() => {
      if (cancelled || pausedRef.current) return;
      void ensureAudioRunning().then(() => {
        if (!cancelled && !pausedRef.current) startCycleRef.current?.();
      });
    }, RESUME_DELAY_MS);

    return () => {
      cancelled = true;
      clearTimeout(handle);
    };
  }, [ready, paused, finalize, ensureAudioRunning]);

  return { voiceState, isSupported };
}
