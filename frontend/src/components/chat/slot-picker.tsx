"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { customerMessage, fetchSlots } from "@/lib/api";
import type { SlotsResponse } from "@/types";
import { cn } from "@/lib/utils";
import { revealInScrollParent } from "@/lib/scroll";
import { LEGAL } from "@/lib/texts";
import {
  formatClock,
  formatDayMonth,
  formatLongDate,
  formatTime,
  formatWeekdayShort,
} from "@/lib/format";

export interface SlotAttendee {
  name: string;
  email: string;
}

interface SlotPickerProps {
  /** "overlay" floats above the avatar video, "inline" sits inside the transcript */
  variant: "overlay" | "inline";
  /** Booking runs in the parent so the confirmation joins the conversation */
  onBook: (start: string, attendee?: SlotAttendee) => Promise<void>;
  disabled?: boolean;
  /** Always collect e-mail in this form (spoken e-mail questions are skipped) */
  needsAttendee?: boolean;
  initialName?: string;
  initialEmail?: string;
}

function formatDay(isoDate: string): { weekday: string; date: string; long: string } {
  // Midday avoids any DST edge shifting the label to the previous day
  const day = new Date(`${isoDate}T12:00:00`);
  return {
    weekday: formatWeekdayShort(day),
    date: formatDayMonth(day),
    long: formatLongDate(day),
  };
}

function formatSlotTime(iso: string): string {
  return formatTime(new Date(iso));
}

function isValidEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}

export function SlotPicker({
  variant,
  onBook,
  disabled,
  needsAttendee = false,
  initialName = "",
  initialEmail = "",
}: SlotPickerProps) {
  const dark = variant === "overlay";

  const [data, setData] = useState<SlotsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeDay, setActiveDay] = useState<string | null>(null);
  const [pendingSlot, setPendingSlot] = useState<string | null>(null);
  const [selectedSlot, setSelectedSlot] = useState<string | null>(null);
  const [name, setName] = useState(initialName);
  const [email, setEmail] = useState(initialEmail);

  /** keepError: reload after a failed booking without wiping its message. */
  const load = useCallback(async (keepError = false) => {
    setLoading(true);
    if (!keepError) setError(null);
    try {
      const res = await fetchSlots();
      setData(res);
      const firstDay = Object.keys(res.slots)[0] ?? null;
      setActiveDay(firstDay);
      if (!firstDay) setError("Im Moment sind leider keine Termine frei.");
    } catch (err) {
      setError(customerMessage(err, "Die Termine konnten nicht geladen werden."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (initialName) setName(initialName);
  }, [initialName]);

  useEffect(() => {
    if (initialEmail) setEmail(initialEmail);
  }, [initialEmail]);

  async function confirmBooking(start: string, attendee?: SlotAttendee) {
    if (pendingSlot || disabled) return;
    setPendingSlot(start);
    setError(null);
    try {
      await onBook(start, attendee);
    } catch (err) {
      setError(
        customerMessage(
          err,
          "Der Termin konnte nicht gebucht werden. Bitte prüfen Sie Ihre E-Mail-Adresse oder wählen Sie einen anderen Termin."
        )
      );
      setPendingSlot(null);
      setSelectedSlot(null);
      void load(true);
    }
  }

  async function handlePick(start: string) {
    if (pendingSlot || disabled) return;
    if (needsAttendee) {
      setSelectedSlot(start);
      setError(null);
      return;
    }
    await confirmBooking(start);
  }

  async function handleConfirmAttendee() {
    if (!selectedSlot) return;
    const trimmedName = name.trim();
    const trimmedEmail = email.trim();
    if (!trimmedName) {
      setError("Bitte geben Sie Ihren Namen ein.");
      return;
    }
    if (!isValidEmail(trimmedEmail)) {
      setError("Bitte geben Sie eine gültige E-Mail-Adresse ein.");
      return;
    }
    await confirmBooking(selectedSlot, {
      name: trimmedName,
      email: trimmedEmail,
    });
  }

  const days = data ? Object.keys(data.slots) : [];
  const times = activeDay && data ? (data.slots[activeDay] ?? []) : [];
  const showForm = Boolean(selectedSlot) && needsAttendee;

  // The calendar grows after loading (and again for the e-mail form) — keep
  // it in view, otherwise the times sit below the fold on phones.
  const rootRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (loading) return;
    const frame = requestAnimationFrame(() => revealInScrollParent(rootRef.current));
    return () => cancelAnimationFrame(frame);
  }, [loading, showForm]);

  const fieldClass = cn(
    "w-full rounded-xl border px-3 py-2 text-base outline-none transition-colors sm:text-[13px]",
    dark
      ? "border-white/20 bg-white/10 text-white placeholder:text-white/40 focus:border-white/50"
      : "border-stone-200 bg-white text-stone-800 placeholder:text-stone-400 focus:border-stone-400"
  );

  return (
    <div
      ref={rootRef}
      className={cn(
        "rounded-2xl border p-3 sm:p-4 animate-in fade-in slide-in-from-bottom-2 duration-300",
        dark
          ? "border-white/15 bg-stone-950/80 text-white shadow-2xl shadow-black/40"
          : "border-stone-200 bg-white text-stone-900 shadow-sm"
      )}
    >
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h3
          className={cn(
            "text-[11px] font-semibold uppercase tracking-wider",
            dark ? "text-white/70" : "text-stone-500"
          )}
        >
          Kostenloser Termin mit unserem Küchenexperten
        </h3>
        {data?.duration_minutes ? (
          <span
            className={cn(
              "shrink-0 whitespace-nowrap text-[11px]",
              dark ? "text-white/40" : "text-stone-400"
            )}
          >
            {data.duration_minutes} Min.
          </span>
        ) : null}
      </div>

      {loading && (
        <div className="flex items-center gap-2.5 py-2">
          <span
            className={cn(
              "size-4 animate-spin rounded-full border-2",
              dark
                ? "border-white/20 border-t-white/70"
                : "border-stone-200 border-t-stone-600"
            )}
          />
          <span
            className={cn("text-xs", dark ? "text-white/60" : "text-stone-500")}
          >
            Kalender wird geladen …
          </span>
        </div>
      )}

      {!loading && days.length > 0 && !showForm && (
        <>
          <div className="-mx-1 mb-3 flex gap-1.5 overflow-x-auto px-1 pb-1">
            {days.map((day) => {
              const { weekday, date } = formatDay(day);
              const active = day === activeDay;
              return (
                <button
                  key={day}
                  type="button"
                  onClick={() => setActiveDay(day)}
                  className={cn(
                    "flex shrink-0 flex-col items-center rounded-xl border px-3 py-1.5 transition-all duration-150",
                    active
                      ? dark
                        ? "border-white bg-white text-stone-900"
                        : "border-stone-900 bg-stone-900 text-white"
                      : dark
                        ? "border-white/15 text-white/70 hover:border-white/40 hover:text-white"
                        : "border-stone-200 text-stone-600 hover:border-stone-400 hover:text-stone-900"
                  )}
                >
                  <span className="text-[10px] font-medium uppercase tracking-wide opacity-70">
                    {weekday}
                  </span>
                  <span className="text-xs font-semibold tabular-nums">
                    {date}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-4">
            {times.map((start) => {
              const busy = pendingSlot === start;
              const blocked = Boolean(pendingSlot) && !busy;
              return (
                <button
                  key={start}
                  type="button"
                  disabled={disabled || Boolean(pendingSlot)}
                  onClick={() => void handlePick(start)}
                  className={cn(
                    "rounded-full border px-2 py-2 text-[13px] font-medium tabular-nums sm:py-1.5 sm:text-xs transition-all duration-150",
                    "hover:scale-[1.03] active:scale-[0.97] disabled:hover:scale-100",
                    busy && "animate-pulse",
                    dark
                      ? busy
                        ? "border-white bg-white text-stone-900"
                        : "border-white/20 bg-white/10 text-white hover:border-white/60 hover:bg-white/20"
                      : busy
                        ? "border-stone-900 bg-stone-900 text-white"
                        : "border-stone-200 bg-white text-stone-700 hover:border-stone-900 hover:shadow-sm",
                    blocked && "opacity-40"
                  )}
                >
                  {busy ? "…" : formatSlotTime(start)}
                </button>
              );
            })}
          </div>

          <p
            className={cn(
              "mt-3 text-[11px] leading-relaxed",
              dark ? "text-white/45" : "text-stone-400"
            )}
          >
            {pendingSlot
              ? "Der Termin wird gebucht …"
              : "Wählen Sie eine Uhrzeit. Danach tragen Sie Ihre E-Mail für die Bestätigung ein und buchen verbindlich."}
          </p>
        </>
      )}

      {showForm && selectedSlot && (
        <div className="space-y-3 animate-in fade-in duration-200">
          <p
            className={cn(
              "text-[13px] font-medium",
              dark ? "text-white" : "text-stone-800"
            )}
          >
            {formatDay(selectedSlot.slice(0, 10)).long} um{" "}
            {formatClock(new Date(selectedSlot))}. Bitte tragen Sie Ihre E-Mail
            für die Bestätigung ein.
          </p>
          <p className={cn("text-[11px]", dark ? "text-white/50" : "text-stone-400")}>
            {LEGAL.bookingNotice}
          </p>
          <div className="space-y-2">
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Ihr Name"
              aria-label="Ihr Name"
              autoComplete="name"
              disabled={Boolean(pendingSlot)}
              className={fieldClass}
            />
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="E-Mail für die Bestätigung"
              aria-label="E-Mail für die Bestätigung"
              autoComplete="email"
              autoFocus
              inputMode="email"
              disabled={Boolean(pendingSlot)}
              className={fieldClass}
            />
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={Boolean(pendingSlot)}
              onClick={() => {
                setSelectedSlot(null);
                setError(null);
              }}
              className={cn(
                "rounded-full border px-4 py-2.5 text-sm font-medium transition-colors sm:px-3 sm:py-1.5 sm:text-xs",
                dark
                  ? "border-white/20 text-white/70 hover:border-white/40 hover:text-white"
                  : "border-stone-200 text-stone-600 hover:border-stone-400 hover:text-stone-900"
              )}
            >
              Zurück
            </button>
            <button
              type="button"
              disabled={Boolean(pendingSlot)}
              onClick={() => void handleConfirmAttendee()}
              className={cn(
                "flex-1 rounded-full px-3 py-2.5 text-sm font-semibold transition-all sm:py-1.5 sm:text-xs",
                pendingSlot && "animate-pulse",
                dark
                  ? "bg-white text-stone-900 hover:bg-white/90"
                  : "bg-stone-900 text-white hover:bg-stone-800"
              )}
            >
              {pendingSlot ? "Wird gebucht …" : "Termin verbindlich buchen"}
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="mt-2 flex items-center justify-between gap-3">
          <p
            className={cn(
              "text-xs",
              dark ? "text-red-300" : "text-red-600"
            )}
          >
            {error}
          </p>
          {!showForm && (
            <button
              type="button"
              onClick={() => void load()}
              className={cn(
                "shrink-0 text-[11px] underline underline-offset-2",
                dark
                  ? "text-white/60 hover:text-white"
                  : "text-stone-500 hover:text-stone-900"
              )}
            >
              Neu laden
            </button>
          )}
        </div>
      )}
    </div>
  );
}
