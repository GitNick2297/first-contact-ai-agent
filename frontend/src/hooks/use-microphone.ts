"use client";

import { useCallback, useRef, useState } from "react";
import { openMicStream } from "@/lib/mic";

export type MicStatus = "idle" | "requesting" | "recording" | "processing" | "error";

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

export function useMicrophone(onResult: (text: string) => void) {
  const [micStatus, setMicStatus] = useState<MicStatus>("idle");
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);

  const isSupported =
    typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices !== "undefined" &&
    typeof MediaRecorder !== "undefined";

  const startRecording = useCallback(async () => {
    if (!isSupported) {
      setMicStatus("error");
      return;
    }

    setMicStatus("requesting");
    try {
      const stream = await openMicStream();
      streamRef.current = stream;

      const mimeType = getPreferredMimeType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      mediaRecorderRef.current = recorder;
      chunksRef.current = [];

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        streamRef.current = null;

        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });

        if (blob.size < 1000) {
          setMicStatus("idle");
          return;
        }

        setMicStatus("processing");
        try {
          const { transcribeAudio } = await import("@/lib/api");
          const text = await transcribeAudio(blob);
          if (text.trim()) {
            onResult(text.trim());
          }
          setMicStatus("idle");
        } catch {
          setMicStatus("error");
          setTimeout(() => setMicStatus("idle"), 2000);
        }
      };

      recorder.start(250);
      setMicStatus("recording");
    } catch {
      setMicStatus("error");
      setTimeout(() => setMicStatus("idle"), 2000);
    }
  }, [isSupported, onResult]);

  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === "recording") {
      mediaRecorderRef.current.stop();
    }
  }, []);

  const toggleRecording = useCallback(() => {
    if (micStatus === "recording") {
      stopRecording();
    } else if (micStatus === "idle") {
      startRecording();
    }
  }, [micStatus, startRecording, stopRecording]);

  return { micStatus, isSupported, toggleRecording };
}
