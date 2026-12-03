"use client";

import { useCallback, useRef, useState } from "react";
import type { Message } from "@/types";
import { cn } from "@/lib/utils";

interface ChatMessageProps {
  message: Message;
  autoTts?: boolean;
  avatarConnected?: boolean;
  avatarSpeak?: (text: string) => void;
}

type PlayState = "idle" | "loading" | "playing";

function SpeakerButton({
  text,
  avatarConnected,
  avatarSpeak,
}: {
  text: string;
  avatarConnected?: boolean;
  avatarSpeak?: (text: string) => void;
}) {
  const [state, setState] = useState<PlayState>("idle");
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const handlePlay = useCallback(async () => {
    if (state === "playing" && audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      setState("idle");
      return;
    }

    if (avatarConnected && avatarSpeak) {
      avatarSpeak(text);
      return;
    }

    setState("loading");
    try {
      const { speakText } = await import("@/lib/api");
      const url = await speakText(text);
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => {
        setState("idle");
        URL.revokeObjectURL(url);
      };
      audio.onerror = () => {
        setState("idle");
        URL.revokeObjectURL(url);
      };
      await audio.play();
      setState("playing");
    } catch {
      setState("idle");
    }
  }, [text, state, avatarConnected, avatarSpeak]);

  return (
    <button
      type="button"
      onClick={handlePlay}
      className={cn(
        "mt-1.5 flex items-center gap-1 text-[10px] transition-colors",
        state === "playing"
          ? "text-stone-700"
          : "text-stone-400 hover:text-stone-600"
      )}
    >
      {state === "loading" ? (
        <div className="size-3 animate-spin rounded-full border border-stone-300 border-t-stone-600" />
      ) : state === "playing" ? (
        <svg className="size-3" viewBox="0 0 24 24" fill="currentColor">
          <rect x="6" y="4" width="4" height="16" rx="1" />
          <rect x="14" y="4" width="4" height="16" rx="1" />
        </svg>
      ) : (
        <svg
          className="size-3"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
        >
          <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
          <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
        </svg>
      )}
      <span>{state === "playing" ? "Stopp" : "Vorlesen"}</span>
    </button>
  );
}

export function ChatMessage({
  message,
  autoTts,
  avatarConnected,
  avatarSpeak,
}: ChatMessageProps) {
  const isUser = message.role === "user";

  return (
    <div
      className={cn(
        "flex gap-2 sm:gap-3 animate-in fade-in slide-in-from-bottom-1 duration-300",
        isUser ? "flex-row-reverse" : "flex-row"
      )}
    >
      {!isUser && (
        <div className="shrink-0 mt-0.5">
          <div className="flex size-8 items-center justify-center rounded-full bg-stone-900 ring-1 ring-stone-700">
            <svg
              className="size-4 text-white"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.5}
              strokeLinecap="round"
            >
              <path d="M3 9h18v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9Z" />
              <path d="M3 9V7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2" />
            </svg>
          </div>
        </div>
      )}

      <div className={cn("max-w-[85%] sm:max-w-[75%]", isUser && "text-right")}>
        <div
          className={cn(
            "rounded-2xl px-4 py-2.5 text-[13.5px] leading-relaxed inline-block text-left",
            isUser
              ? "rounded-br-md bg-stone-900 text-white"
              : "rounded-tl-md bg-white text-stone-800 shadow-sm ring-1 ring-stone-100"
          )}
        >
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>
        {!isUser && !autoTts && (
          <SpeakerButton
            text={message.content}
            avatarConnected={avatarConnected}
            avatarSpeak={avatarSpeak}
          />
        )}
      </div>
    </div>
  );
}
