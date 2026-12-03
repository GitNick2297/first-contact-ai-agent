"use client";

import { memo } from "react";
import Image from "next/image";
import type { AvatarHandle } from "@/hooks/use-avatar";
import { cn } from "@/lib/utils";

interface AvatarPanelProps {
  avatar: AvatarHandle;
  className?: string;
}

function StatusBadge({ status }: { status: AvatarHandle["status"] }) {
  const config = {
    inactive: { label: "Aus", color: "bg-stone-500", pulse: false },
    loading: { label: "Verbindet …", color: "bg-amber-500", pulse: true },
    connected: { label: "An", color: "bg-emerald-500", pulse: false },
    speaking: { label: "Spricht …", color: "bg-blue-500", pulse: true },
    disconnected: { label: "Getrennt", color: "bg-stone-400", pulse: false },
    error: { label: "Fehler", color: "bg-red-500", pulse: false },
  }[status];

  return (
    <div className="flex items-center gap-2">
      <div className="relative flex items-center justify-center">
        {config.pulse && (
          <div
            className={cn(
              "absolute size-2.5 rounded-full opacity-40 animate-ping",
              config.color
            )}
          />
        )}
        <div className={cn("size-2 rounded-full", config.color)} />
      </div>
      <span className="text-[11px] font-medium text-stone-400">
        {config.label}
      </span>
    </div>
  );
}

const SPEAKING_BAR_HEIGHTS = [6, 12, 8, 14];

/** Voice mode without a video avatar (NEXT_PUBLIC_AVATAR_PROVIDER=none). */
function StaticPanel({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "relative flex h-full w-full flex-col items-center justify-center gap-4 overflow-hidden bg-stone-950",
        className
      )}
    >
      <Image
        src="/chatbot.png"
        alt=""
        width={112}
        height={168}
        className="size-28 rounded-full object-cover object-top ring-1 ring-stone-700"
      />
      <div className="text-center">
        <h3 className="text-sm font-semibold text-white">Clara, Terminassistentin</h3>
        <p className="text-[11px] text-stone-400">Sprachgespräch ohne Video</p>
      </div>
    </div>
  );
}

function AvatarPanelImpl({ avatar, className }: AvatarPanelProps) {
  if (!avatar.enabled) return <StaticPanel className={className} />;
  return <VideoPanel avatar={avatar} className={className} />;
}

function VideoPanel({ avatar, className }: AvatarPanelProps) {
  // Destructure up front: passing `avatar.bindVideo` as a ref would make the
  // React compiler treat the whole handle as a ref and reject reads in render.
  const { status, errorMessage, startAvatar, stopAvatar, reconnect, bindVideo } =
    avatar;
  const isActive =
    status === "connected" || status === "speaking";
  const showStartCta = status === "inactive";

  return (
    <div
      className={cn(
        "relative flex h-full w-full flex-col overflow-hidden bg-stone-950",
        className
      )}
    >
      {/* Video fills the full space */}
      <video
        ref={bindVideo}
        autoPlay
        playsInline
        muted={!isActive}
        className={cn(
          "absolute inset-0 h-full w-full object-cover transition-opacity duration-700",
          isActive ? "opacity-100" : "opacity-30"
        )}
      />

      {/* Subtle vignette overlay for depth */}
      <div className="pointer-events-none absolute inset-0 bg-radial-[ellipse_at_center] from-transparent via-transparent to-stone-950/60" />

      {/* Bottom gradient for overlay text readability */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-stone-950/90 to-transparent" />

      {/* ── Start CTA ── */}
      {showStartCta && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-8">
          <button
            type="button"
            onClick={startAvatar}
            className="group relative flex flex-col items-center gap-5 focus:outline-none"
            aria-label="Gespräch starten"
          >
            {/* Outermost slow pulse ring */}
            <span className="pointer-events-none absolute -inset-10 animate-ping rounded-full bg-white/5 [animation-duration:2.5s]" />
            {/* Mid ring */}
            <span className="pointer-events-none absolute -inset-5 rounded-full border border-white/15 bg-white/5 backdrop-blur-sm" />
            {/* Button circle */}
            <span
              className={cn(
                "relative flex size-24 items-center justify-center rounded-full",
                "bg-white shadow-[0_0_0_1px_rgba(255,255,255,0.15),0_8px_40px_rgba(255,255,255,0.25)]",
                "transition-all duration-300",
                "group-hover:scale-110 group-hover:shadow-[0_0_0_1px_rgba(255,255,255,0.3),0_8px_60px_rgba(255,255,255,0.4)]",
                "group-active:scale-95"
              )}
            >
              <svg
                className="ml-1.5 size-9 text-stone-900"
                viewBox="0 0 24 24"
                fill="currentColor"
                aria-hidden="true"
              >
                <polygon points="5 3 19 12 5 21 5 3" />
              </svg>
            </span>

            {/* Label */}
            <span className="text-sm font-semibold tracking-widest text-white uppercase drop-shadow-lg">
              Gespräch starten
            </span>
          </button>

          <p className="max-w-[220px] text-center text-[11px] leading-relaxed text-stone-500">
            Starten Sie das Videogespräch mit Clara, Ihrer Assistentin für
            die Buchung Ihres Küchentermins.
          </p>
        </div>
      )}

      {/* ── Loading ── */}
      {status === "loading" && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-stone-950/80">
          <div className="size-12 animate-spin rounded-full border-2 border-stone-700 border-t-stone-300" />
          <p className="mt-4 text-xs text-stone-500">Avatar wird geladen …</p>
        </div>
      )}

      {/* ── Speaking waveform ── */}
      {status === "speaking" && (
        <div className="absolute inset-x-0 bottom-20 flex justify-center">
          {/* No backdrop-blur here: a live blur over playing video forces a
              full recomposite every frame and stutters the stream. */}
          <div className="flex items-center gap-1.5 rounded-full border border-blue-500/30 bg-blue-950/70 px-4 py-2">
            <div className="flex items-end gap-0.5">
              {SPEAKING_BAR_HEIGHTS.map((h, i) => (
                <div
                  key={i}
                  className="w-0.5 rounded-full bg-blue-400 animate-pulse"
                  style={{
                    height: `${h}px`,
                    animationDelay: `${i * 150}ms`,
                  }}
                />
              ))}
            </div>
            <span className="ml-2 text-[10px] font-medium text-blue-300">
              Spricht …
            </span>
          </div>
        </div>
      )}

      {/* ── Bottom overlay: name + status + controls ── */}
      <div className="absolute inset-x-0 bottom-0 px-6 py-5">
        <div className="flex items-end justify-between">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Clara, Terminassistentin
            </h3>
            <p className="text-[11px] text-stone-400">
              Ihr Termin mit unseren Küchenexperten
            </p>
          </div>
          <StatusBadge status={status} />
        </div>

        {status === "error" && errorMessage && (
          <p className="mt-2 rounded-lg bg-red-950/80 px-3 py-2 text-[11px] text-red-400 leading-relaxed">
            {errorMessage}
          </p>
        )}

        {isActive && (
          <button
            type="button"
            onClick={stopAvatar}
            className="mt-3 w-full rounded-lg border border-stone-700/60 bg-stone-950/70 px-3 py-2 text-xs font-medium text-stone-400 transition-colors hover:border-stone-500 hover:text-stone-200"
          >
            Avatar ausschalten
          </button>
        )}

        {(status === "error" || status === "disconnected") && (
          <button
            type="button"
            onClick={reconnect}
            className="mt-3 w-full rounded-lg bg-stone-800/90 px-3 py-2 text-xs font-medium text-stone-300 transition-colors hover:bg-stone-700/90"
          >
            {status === "error"
              ? "Neu verbinden"
              : "Verbindung wiederherstellen"}
          </button>
        )}
      </div>
    </div>
  );
}

export const AvatarPanel = memo(AvatarPanelImpl);
