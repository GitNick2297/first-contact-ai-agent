"use client";

import type { ChatMode } from "@/types";
import { cn } from "@/lib/utils";

interface ModeToggleProps {
  mode: ChatMode;
  onChange: (mode: ChatMode) => void;
  disabled?: boolean;
}

const OPTIONS: Array<{ value: ChatMode; label: string }> = [
  { value: "voice", label: "Sprechen" },
  { value: "text", label: "Schreiben" },
];

export function ModeToggle({ mode, onChange, disabled }: ModeToggleProps) {
  return (
    <div
      role="group"
      aria-label="Eingabeart"
      className="flex shrink-0 items-center gap-0.5 rounded-full border border-stone-200 bg-stone-100/80 p-0.5"
    >
      {OPTIONS.map((option) => {
        const active = option.value === mode;
        return (
          <button
            key={option.value}
            type="button"
            disabled={disabled || active}
            aria-pressed={active}
            onClick={() => onChange(option.value)}
            className={cn(
              "rounded-full px-3 py-1.5 text-[11px] font-medium transition-all duration-200",
              active
                ? "bg-white text-stone-900 shadow-sm"
                : "text-stone-500 hover:text-stone-800",
              disabled && !active && "cursor-not-allowed opacity-50"
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
