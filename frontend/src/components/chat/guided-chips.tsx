"use client";

import { useState, useRef, useEffect } from "react";
import type { GuidedInputs } from "@/types";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { revealInScrollParent } from "@/lib/scroll";

interface GuidedChipsProps {
  guidedInputs: GuidedInputs;
  onConfirm: (values: string[]) => void;
  /** "overlay" sits over the avatar in voice mode */
  variant?: "inline" | "overlay";
}

function isTouchScreen(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(pointer: coarse)").matches;
}

// Keyed by the topic labels from backend/app/agents/prompts.py (TOPIC_DETECTION_MAP)
const CONTEXT_HINTS: Record<string, string> = {
  Küchenstil: "Zum Beispiel Vorbilder, Farbwünsche, Materialien …",
  Sonderwünsche: "Zum Beispiel bestimmte Geräte, Marken, besondere Ideen …",
};

export function GuidedChips({
  guidedInputs,
  onConfirm,
  variant = "inline",
}: GuidedChipsProps) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [showContext, setShowContext] = useState(false);
  const [contextText, setContextText] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const overlay = variant === "overlay";

  useEffect(() => {
    // No auto-focus on touch screens: the keyboard would cover the buttons.
    if (showContext && textareaRef.current && !isTouchScreen()) {
      textareaRef.current.focus();
    }
  }, [showContext]);

  // The confirm area appears below the chips — keep it in view on small screens.
  const expanded = selected.size > 0;
  useEffect(() => {
    if (!expanded) return;
    const frame = requestAnimationFrame(() => revealInScrollParent(rootRef.current));
    return () => cancelAnimationFrame(frame);
  }, [expanded, showContext]);

  function toggle(value: string) {
    if (!guidedInputs.allow_multiple) {
      setSelected(new Set([value]));
      setShowContext(true);
      return;
    }
    const next = new Set(selected);
    if (next.has(value)) next.delete(value);
    else next.add(value);
    setSelected(next);
  }

  function handleConfirm() {
    const values = Array.from(selected);
    if (values.length === 0) return;
    const extra = contextText.trim();
    if (extra) {
      onConfirm([...values, `(${extra})`]);
    } else {
      onConfirm(values);
    }
  }

  function handleSkipContext() {
    onConfirm(Array.from(selected));
  }

  const hint = CONTEXT_HINTS[guidedInputs.topic] || "Gibt es dazu noch etwas, das Ihnen wichtig ist?";

  return (
    <div
      ref={rootRef}
      className={cn(
        "space-y-2.5 animate-in fade-in slide-in-from-bottom-2 duration-300",
        overlay
          ? "rounded-2xl border border-white/15 bg-stone-950/80 p-4 text-white shadow-2xl shadow-black/40"
          : "sm:ml-[44px]"
      )}
    >
      <p
        className={cn(
          "text-[11px] font-medium uppercase tracking-wider",
          overlay ? "text-white/70" : "text-stone-500"
        )}
      >
        {guidedInputs.topic}
        {guidedInputs.allow_multiple && (
          <span className="ml-1 normal-case tracking-normal opacity-60">
            (Mehrfachauswahl möglich)
          </span>
        )}
      </p>

      <div className="flex flex-wrap gap-2">
        {guidedInputs.options.map((option) => {
          const isActive = selected.has(option.value);
          return (
            <button
              key={option.value}
              type="button"
              onClick={() => toggle(option.value)}
              className={cn(
                "inline-flex items-center rounded-full border px-3.5 py-2 text-[13px] font-medium sm:py-1.5 sm:text-xs transition-all duration-150",
                "hover:scale-[1.02] active:scale-[0.98]",
                overlay
                  ? isActive
                    ? "border-white bg-white text-stone-900 shadow-sm"
                    : "border-white/20 bg-white/10 text-white hover:border-white/60 hover:bg-white/20"
                  : isActive
                    ? "border-stone-900 bg-stone-900 text-white shadow-sm"
                    : "border-stone-200 bg-white text-stone-700 hover:border-stone-400 hover:shadow-sm"
              )}
            >
              {option.label}
            </button>
          );
        })}
      </div>

      {showContext && selected.size > 0 && !guidedInputs.allow_multiple && (
        <div className="space-y-2 animate-in fade-in slide-in-from-bottom-1 duration-200">
          <p
            className={cn(
              "text-xs",
              overlay ? "text-white/60" : "text-stone-500"
            )}
          >
            Möchten Sie noch etwas ergänzen? Oder sprechen Sie einfach frei.
          </p>
          <textarea
            ref={textareaRef}
            value={contextText}
            onChange={(e) => setContextText(e.target.value)}
            placeholder={hint}
            rows={2}
            className={cn(
              "w-full resize-none rounded-xl border px-3 py-2 text-base focus:outline-none sm:text-xs",
              overlay
                ? "border-white/20 bg-white/10 text-white placeholder:text-white/40 focus:border-white/50"
                : "border-stone-200 bg-white text-stone-800 placeholder:text-stone-400 focus:border-stone-400"
            )}
          />
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              onClick={handleConfirm}
              className={cn(
                "h-9 rounded-full px-4 text-sm sm:h-7 sm:px-3 sm:text-xs",
                overlay
                  ? "bg-white text-stone-900 hover:bg-white/90"
                  : "bg-stone-900 hover:bg-stone-800"
              )}
            >
              {contextText.trim() ? "Mit Ergänzung senden" : "So bestätigen"}
            </Button>
            {contextText.trim() === "" && (
              <button
                type="button"
                onClick={handleSkipContext}
                className={cn(
                  "text-[11px] transition-colors",
                  overlay
                    ? "text-white/50 hover:text-white"
                    : "text-stone-400 hover:text-stone-600"
                )}
              >
                Überspringen
              </button>
            )}
          </div>
        </div>
      )}

      {guidedInputs.allow_multiple && selected.size > 0 && (
        <div className="space-y-2 animate-in fade-in duration-200">
          <p
            className={cn(
              "text-xs",
              overlay ? "text-white/60" : "text-stone-500"
            )}
          >
            Tippen Sie eine Auswahl an oder sprechen Sie einfach frei.
          </p>
          <textarea
            value={contextText}
            onChange={(e) => setContextText(e.target.value)}
            placeholder={hint}
            rows={2}
            className={cn(
              "w-full resize-none rounded-xl border px-3 py-2 text-base focus:outline-none sm:text-xs",
              overlay
                ? "border-white/20 bg-white/10 text-white placeholder:text-white/40 focus:border-white/50"
                : "border-stone-200 bg-white text-stone-800 placeholder:text-stone-400 focus:border-stone-400"
            )}
          />
          <Button
            size="sm"
            onClick={handleConfirm}
            className={cn(
              "h-9 rounded-full px-4 text-sm sm:h-7 sm:px-3 sm:text-xs",
              overlay
                ? "bg-white text-stone-900 hover:bg-white/90"
                : "bg-stone-900 hover:bg-stone-800"
            )}
          >
            {contextText.trim()
              ? "Auswahl mit Ergänzung bestätigen"
              : "Auswahl bestätigen"}
          </Button>
        </div>
      )}
    </div>
  );
}
