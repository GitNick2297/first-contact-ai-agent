"use client";

import type { ChatMode } from "@/types";
import { cn } from "@/lib/utils";
import { LEGAL } from "@/lib/texts";

interface ModeSelectProps {
  onSelect: (mode: ChatMode) => void;
}

function MicIcon({ className }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
    >
      <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
      <line x1="12" x2="12" y1="19" y2="22" />
    </svg>
  );
}

function ChatIcon({ className }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2Z" />
      <path d="M8 9h8" />
      <path d="M8 13h5" />
    </svg>
  );
}

interface ModeCardProps {
  title: string;
  subtitle: string;
  bullets: string[];
  icon: React.ReactNode;
  tone: "dark" | "light";
  onClick: () => void;
}

function ModeCard({
  title,
  subtitle,
  bullets,
  icon,
  tone,
  onClick,
}: ModeCardProps) {
  const dark = tone === "dark";
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "group flex w-full max-w-sm flex-col gap-3 rounded-3xl border p-5 text-left sm:gap-5 sm:p-7 transition-all duration-300",
        "hover:-translate-y-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2",
        dark
          ? "border-stone-800 bg-stone-900 text-white shadow-xl shadow-stone-900/20 hover:shadow-2xl hover:shadow-stone-900/30 focus-visible:ring-stone-900"
          : "border-stone-200 bg-white text-stone-900 shadow-sm hover:border-stone-300 hover:shadow-lg focus-visible:ring-stone-400"
      )}
    >
      <div
        className={cn(
          "flex size-10 items-center justify-center rounded-2xl sm:size-12 transition-transform duration-300 group-hover:scale-105",
          dark ? "bg-white/10 text-white" : "bg-stone-100 text-stone-700"
        )}
      >
        {icon}
      </div>

      <div className="space-y-1">
        <h3 className="text-lg font-semibold tracking-tight">{title}</h3>
        <p className={cn("text-[13px]", dark ? "text-stone-400" : "text-stone-500")}>
          {subtitle}
        </p>
      </div>

      {/* Phones: bullets hidden so both cards fit on one screen */}
      <ul className="hidden space-y-2 sm:block">
        {bullets.map((b) => (
          <li
            key={b}
            className={cn(
              "flex gap-2.5 text-[12.5px] leading-relaxed",
              dark ? "text-stone-300" : "text-stone-600"
            )}
          >
            <svg
              className={cn(
                "mt-0.5 size-3.5 shrink-0",
                dark ? "text-emerald-400" : "text-emerald-600"
              )}
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2.5}
              strokeLinecap="round"
            >
              <path d="M20 6 9 17l-5-5" />
            </svg>
            {b}
          </li>
        ))}
      </ul>

      <span
        className={cn(
          "mt-1 inline-flex items-center gap-1.5 text-[13px] font-semibold",
          dark ? "text-white" : "text-stone-900"
        )}
      >
        Auswählen
        <svg
          className="size-4 transition-transform duration-300 group-hover:translate-x-1"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
        >
          <path d="M5 12h14M12 5l7 7-7 7" />
        </svg>
      </span>
    </button>
  );
}

export function ModeSelect({ onSelect }: ModeSelectProps) {
  return (
    <main className="flex min-h-0 flex-1 overflow-y-auto bg-stone-50 px-4 py-6 sm:px-6 sm:py-10">
      {/* m-auto instead of justify-center: centred when it fits, scrollable from the top when not */}
      <div className="m-auto flex w-full max-w-3xl flex-col items-center gap-6 sm:gap-10">
        <div className="space-y-2.5 text-center">
          <h2 className="text-xl font-semibold sm:text-2xl tracking-tight text-stone-900">
            Wie möchten Sie beraten werden?
          </h2>
          <p className="mx-auto max-w-md text-sm leading-relaxed text-stone-500">
            Wählen Sie, wie Sie mit Clara sprechen möchten. Sie können später
            jederzeit wechseln, Ihr Gesprächsverlauf bleibt dabei erhalten.
          </p>
        </div>

        <div className="flex w-full flex-col items-center gap-4 sm:flex-row sm:items-stretch sm:justify-center sm:gap-5">
          <ModeCard
            tone="dark"
            title="Sprachmodus"
            subtitle="Persönliches Videogespräch mit Clara"
            icon={<MicIcon className="size-6" />}
            bullets={[
              "Einfach frei sprechen, ganz ohne Knopfdruck",
              "Nach einer kurzen Pause wird Ihre Antwort automatisch gesendet",
              "Bleibt es länger still, fragt Clara freundlich nach",
            ]}
            onClick={() => onSelect("voice")}
          />
          <ModeCard
            tone="light"
            title="Chatmodus"
            subtitle="Klassisch schreiben, ganz ohne Ton"
            icon={<ChatIcon className="size-6" />}
            bullets={[
              "Antworten Sie in Ihrem eigenen Tempo",
              "Der Gesprächsverlauf steht im Mittelpunkt",
              "Ideal unterwegs oder in ruhiger Umgebung",
            ]}
            onClick={() => onSelect("text")}
          />
        </div>

        <p className="mx-auto max-w-2xl text-center text-[11px] leading-relaxed text-stone-500">
          {LEGAL.voiceNotice}{" "}
          {LEGAL.privacyUrl && (
            <a
              href={LEGAL.privacyUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="underline underline-offset-2 hover:text-stone-900"
            >
              Mehr dazu in unserer Datenschutzerklärung.
            </a>
          )}
        </p>
      </div>
    </main>
  );
}
