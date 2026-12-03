"use client";

import Image from "next/image";
import type { ChatStatus } from "@/types";
import { cn } from "@/lib/utils";

const STATUS_LABELS: Record<string, string> = {
  thinking: "Clara überlegt",
  analyzing: "Ihre Angaben werden ausgewertet",
  processing: "Ihre Anfrage wird aktualisiert",
};

export function StatusIndicator({
  status,
  className,
}: {
  status: ChatStatus;
  className?: string;
}) {
  if (status === "idle" || status === "error") return null;
  const label = STATUS_LABELS[status] || "Einen Moment";

  return (
    <div className={cn("flex gap-3 animate-in fade-in duration-300", className)}>
      <div className="shrink-0 mt-0.5">
        <Image src="/chatbot.png" alt="" width={32} height={32} className="rounded-full ring-1 ring-stone-200" />
      </div>
      <div className="rounded-2xl rounded-tl-md bg-white px-4 py-3 shadow-sm ring-1 ring-stone-100">
        <div className="flex items-center gap-2.5">
          <div className="flex items-center gap-1">
            {[0, 1, 2].map((i) => (
              <div
                key={i}
                className="size-1.5 rounded-full bg-stone-400 animate-pulse"
                style={{ animationDelay: `${i * 200}ms` }}
              />
            ))}
          </div>
          <span className="text-xs text-stone-500">{label}…</span>
        </div>
      </div>
    </div>
  );
}
