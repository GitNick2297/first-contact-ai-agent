"use client";

import { useState } from "react";
import { Slider } from "@/components/ui/slider";
import { Button } from "@/components/ui/button";
import { describeBudget, formatBound } from "@/lib/budget";
import { formatEuro } from "@/lib/format";
import { cn } from "@/lib/utils";

interface BudgetSliderProps {
  config: { min: number; max: number; step: number; unit: string };
  onConfirm: (value: string) => void;
  variant?: "inline" | "overlay";
}

function initialRange(config: BudgetSliderProps["config"]): [number, number] {
  const snap = (v: number) =>
    Math.min(config.max, Math.max(config.min, Math.round(v / config.step) * config.step));
  // Start in the middle third, e.g. 10.000–20.000 € on a 0–30.000 € scale
  const span = config.max - config.min;
  return [snap(config.min + span / 3), snap(config.min + (2 * span) / 3)];
}

export function BudgetSlider({
  config,
  onConfirm,
  variant = "inline",
}: BudgetSliderProps) {
  const [range, setRange] = useState<[number, number]>(() => initialRange(config));
  const overlay = variant === "overlay";

  return (
    <div
      className={cn(
        "space-y-4 animate-in fade-in slide-in-from-bottom-2 duration-300",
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
        Budgetvorstellung
      </p>

      <div
        className={cn(
          "space-y-4 rounded-xl p-4 sm:space-y-5 sm:p-5",
          overlay
            ? "bg-white/10 ring-1 ring-white/10"
            : "bg-white shadow-sm ring-1 ring-stone-100"
        )}
      >
        <div className="text-center">
          <span
            className={cn(
              "text-xl font-semibold tabular-nums sm:text-2xl",
              overlay ? "text-white" : "text-stone-900"
            )}
          >
            {range[0] === range[1]
              ? formatBound(range[0], config.max)
              : `${formatBound(range[0], config.max)} – ${formatBound(range[1], config.max)}`}
          </span>
        </div>

        <Slider
          value={range}
          onValueChange={(v) => setRange(v as [number, number])}
          min={config.min}
          max={config.max}
          step={config.step}
          thumbLabels={["Budget von", "Budget bis"]}
        />

        <div
          className={cn(
            "flex justify-between text-[10px] tabular-nums",
            overlay ? "text-white/40" : "text-stone-400"
          )}
        >
          <span>{formatEuro(config.min)}</span>
          <span>{formatBound(config.max, config.max)}</span>
        </div>

        <p
          className={cn(
            "text-center text-[11px]",
            overlay ? "text-white/50" : "text-stone-400"
          )}
        >
          Stellen Sie Ihren Rahmen ein oder sprechen Sie einfach frei.
        </p>

        <Button
          onClick={() => onConfirm(describeBudget(range, config))}
          className={cn(
            "h-9 w-full rounded-full",
            overlay
              ? "bg-white text-stone-900 hover:bg-white/90"
              : "bg-stone-900 hover:bg-stone-800"
          )}
          size="sm"
        >
          Budget bestätigen
        </Button>
      </div>
    </div>
  );
}
