"use client";

import { useState, useRef, type KeyboardEvent } from "react";
import { Button } from "@/components/ui/button";
import { useMicrophone, type MicStatus } from "@/hooks/use-microphone";
import { cn } from "@/lib/utils";

interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
  placeholder?: string;
  /** Subtle attention highlight while the assistant explains the UI */
  highlight?: boolean;
  /** Chat mode is writing-only — speech lives in its own mode */
  showMic?: boolean;
}

function MicIcon({ status }: { status: MicStatus }) {
  if (status === "recording") {
    return (
      <div className="relative flex items-center justify-center">
        <div className="absolute size-6 animate-ping rounded-full bg-red-400 opacity-40" />
        <div className="size-3 rounded-full bg-red-500" />
      </div>
    );
  }
  if (status === "processing") {
    return <div className="size-4 animate-spin rounded-full border-2 border-stone-400/30 border-t-stone-600" />;
  }
  return (
    <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round">
      <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
      <line x1="12" x2="12" y1="19" y2="22" />
    </svg>
  );
}

export function ChatInput({
  onSend,
  disabled = false,
  placeholder = "Ihre Nachricht …",
  highlight = false,
  showMic = true,
}: ChatInputProps) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const { micStatus, isSupported, toggleRecording } = useMicrophone((text) => {
    onSend(text);
  });

  const isRecording = micStatus === "recording";
  const isMicBusy = micStatus === "processing" || micStatus === "requesting";

  function handleSend() {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setValue("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  function handleInput() {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`;
  }

  return (
    <div className="space-y-1.5">
      {showMic && isRecording && (
        <div className="flex items-center justify-center gap-2 text-xs text-red-600 animate-in fade-in duration-200">
          <div className="size-1.5 rounded-full bg-red-500 animate-pulse" />
          Aufnahme läuft, zum Beenden antippen
        </div>
      )}
      <div
        className={cn(
          "flex items-end gap-2 rounded-2xl border bg-white p-2.5 shadow-sm transition-all duration-700",
          isRecording
            ? "border-red-300 shadow-red-100"
            : highlight
              ? "border-amber-400/70 shadow-[0_0_0_3px_rgba(251,191,36,0.15)]"
              : "border-stone-200 focus-within:shadow-md focus-within:border-stone-300"
        )}
      >
        {showMic && isSupported && (
          <Button
            type="button"
            onClick={toggleRecording}
            disabled={disabled || isMicBusy}
            size="icon"
            variant="ghost"
            aria-label={isRecording ? "Aufnahme beenden" : "Spracheingabe starten"}
            className={cn(
              "shrink-0 size-8 rounded-xl transition-all duration-700",
              isRecording
                ? "bg-red-50 text-red-600 hover:bg-red-100"
                : highlight
                  ? "bg-amber-50 text-amber-600 ring-2 ring-amber-400/60 hover:bg-amber-100"
                  : "text-stone-500 hover:text-stone-700 hover:bg-stone-100"
            )}
          >
            <MicIcon status={micStatus} />
          </Button>
        )}
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          onInput={handleInput}
          placeholder={isRecording ? "Sprechen Sie jetzt …" : placeholder}
          maxLength={2000}
          aria-label="Ihre Nachricht"
          disabled={disabled || isRecording}
          rows={1}
          className={cn(
            "min-w-0 flex-1 resize-none bg-transparent px-2 py-1 text-base leading-relaxed text-stone-800 sm:text-[13.5px]",
            "placeholder:text-stone-400 focus:outline-none",
            "disabled:cursor-not-allowed disabled:opacity-50"
          )}
        />
        <Button
          onClick={handleSend}
          disabled={disabled || !value.trim() || isRecording}
          size="icon"
          aria-label="Nachricht senden"
          className="shrink-0 size-8 rounded-xl bg-stone-900 hover:bg-stone-800"
        >
          <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round">
            <path d="M5 12h14M12 5l7 7-7 7" />
          </svg>
        </Button>
      </div>
    </div>
  );
}
