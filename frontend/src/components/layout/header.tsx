"use client";

import { Progress } from "@/components/ui/progress";
import { formatPercent } from "@/lib/format";
import { BRAND } from "@/lib/texts";

interface HeaderProps {
  progress: number;
}

const STEPS = ["Küche", "Angaben", "Kontakt", "Termin"];

function getActiveStep(progress: number): number {
  if (progress >= 100) return 4;
  if (progress >= 85) return 3;
  if (progress >= 70) return 2;
  if (progress >= 10) return 1;
  return 0;
}

export function Header({ progress }: HeaderProps) {
  const activeStep = getActiveStep(progress);

  return (
    <header className="sticky top-0 z-50 border-b border-stone-200 bg-white/90 backdrop-blur-xl">
      <div className="flex items-center justify-between gap-3 px-4 py-2.5 sm:px-6 sm:py-3">
        <div className="flex items-center gap-3">
          <div className="flex size-9 items-center justify-center rounded-xl bg-stone-900">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.5}
              strokeLinecap="round"
              strokeLinejoin="round"
              className="size-5 text-white"
            >
              <path d="M3 9h18v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9Z" />
              <path d="M3 9V7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2" />
              <path d="M12 9v4" />
              <path d="M8 13h8" />
            </svg>
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-stone-900">
              {BRAND.name}
            </h1>
            <p className="text-[11px] text-stone-500">{BRAND.tagline}</p>
          </div>
        </div>

        {/* Phones: steps don't fit, show the progress only */}
        <div className="flex items-center gap-2 sm:hidden">
          <Progress value={Math.round(progress)} className="w-16 h-1.5" />
          <span className="text-xs font-semibold tabular-nums text-stone-700">
            {formatPercent(progress)}
          </span>
        </div>

        <div className="hidden sm:flex items-center gap-6">
          <div className="flex items-center gap-1">
            {STEPS.map((step, i) => (
              <div key={step} className="flex items-center">
                <div className="flex items-center gap-1.5">
                  <div
                    className={`flex size-5 items-center justify-center rounded-full text-[10px] font-semibold transition-colors ${
                      i < activeStep
                        ? "bg-stone-900 text-white"
                        : i === activeStep
                          ? "bg-stone-900 text-white ring-2 ring-stone-900/20 ring-offset-1"
                          : "bg-stone-200 text-stone-500"
                    }`}
                  >
                    {i < activeStep ? (
                      <svg className="size-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={3}>
                        <path d="M20 6 9 17l-5-5" />
                      </svg>
                    ) : (
                      i + 1
                    )}
                  </div>
                  <span className={`text-xs ${i <= activeStep ? "text-stone-900 font-medium" : "text-stone-400"}`}>
                    {step}
                  </span>
                </div>
                {i < STEPS.length - 1 && (
                  <div className={`mx-2 h-px w-6 ${i < activeStep ? "bg-stone-900" : "bg-stone-200"}`} />
                )}
              </div>
            ))}
          </div>

          <div className="flex items-center gap-2 pl-4 border-l border-stone-200">
            <Progress value={Math.round(progress)} className="w-24 h-1.5" />
            <span className="text-xs font-semibold tabular-nums text-stone-700">
              {formatPercent(progress)}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}
