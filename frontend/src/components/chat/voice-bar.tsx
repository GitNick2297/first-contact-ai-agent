"use client";

import type { VoiceState } from "@/hooks/use-voice-capture";
import { cn } from "@/lib/utils";

interface VoiceBarProps {
  voiceState: VoiceState;
  /** Clara is currently talking — the skip button is offered while true */
  agentSpeaking: boolean;
  /** Clara is generating her answer */
  thinking: boolean;
  onSkip: () => void;
  onSwitchToText: () => void;
}

const LEVEL_BARS = [8, 14, 10, 16, 9];

function StatusPill({
  tone,
  children,
  animated,
}: {
  tone: "neutral" | "live" | "busy";
  children: React.ReactNode;
  animated?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex items-center gap-2.5 rounded-full border px-4 py-2 text-xs font-medium transition-colors duration-300",
        tone === "live" && "border-emerald-200 bg-emerald-50 text-emerald-700",
        tone === "busy" && "border-stone-200 bg-stone-100 text-stone-600",
        tone === "neutral" && "border-stone-200 bg-white text-stone-500"
      )}
    >
      {animated ? (
        <div className="flex items-end gap-0.5">
          {LEVEL_BARS.map((h, i) => (
            <div
              key={i}
              className="w-0.5 animate-pulse rounded-full bg-current"
              style={{ height: `${h}px`, animationDelay: `${i * 120}ms` }}
            />
          ))}
        </div>
      ) : (
        <span className="relative flex size-2 items-center justify-center">
          <span className="size-2 rounded-full bg-current opacity-70" />
        </span>
      )}
      {children}
    </div>
  );
}

export function VoiceBar({
  voiceState,
  agentSpeaking,
  thinking,
  onSkip,
  onSwitchToText,
}: VoiceBarProps) {
  const blocked = voiceState === "denied" || voiceState === "error";

  return (
    <div className="flex flex-col items-center gap-2">
      {/* Discreet skip control, sitting directly beneath the avatar */}
      <button
        type="button"
        onClick={onSkip}
        className={cn(
          "flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] text-stone-400",
          "transition-all duration-300 hover:bg-stone-100 hover:text-stone-600",
          agentSpeaking
            ? "pointer-events-auto opacity-100"
            : "pointer-events-none opacity-0"
        )}
        aria-hidden={!agentSpeaking}
        tabIndex={agentSpeaking ? 0 : -1}
      >
        <svg
          className="size-3"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="m5 4 10 8-10 8V4Z" />
          <line x1="19" x2="19" y1="5" y2="19" />
        </svg>
        Überspringen
      </button>

      {blocked ? (
        <div className="flex flex-col items-center gap-1.5">
          <StatusPill tone="neutral">
            {voiceState === "denied"
              ? "Kein Zugriff auf das Mikrofon"
              : "Mikrofon nicht verfügbar"}
          </StatusPill>
          <button
            type="button"
            onClick={onSwitchToText}
            className="text-[11px] text-stone-500 underline underline-offset-2 hover:text-stone-800"
          >
            Lieber schreiben
          </button>
        </div>
      ) : thinking ? (
        <StatusPill tone="busy">Clara überlegt …</StatusPill>
      ) : agentSpeaking ? (
        <StatusPill tone="busy" animated>
          Clara spricht …
        </StatusPill>
      ) : voiceState === "speaking" ? (
        <StatusPill tone="live" animated>
          Ich höre Ihnen zu …
        </StatusPill>
      ) : voiceState === "processing" ? (
        <StatusPill tone="busy">Einen Moment …</StatusPill>
      ) : voiceState === "listening" ? (
        <StatusPill tone="live">Sprechen Sie einfach los</StatusPill>
      ) : (
        <StatusPill tone="neutral">Mikrofon wird vorbereitet …</StatusPill>
      )}
    </div>
  );
}
