"use client";

import type { CollectedData } from "@/types";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import { formatPercent } from "@/lib/format";
import { FIELD_LABELS, SECTION_TITLES } from "@/lib/texts";

interface SidebarProps {
  data: CollectedData;
  progress: number;
  className?: string;
  /** Subtle attention highlight while the assistant explains the UI */
  highlight?: boolean;
}

function DataField({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1">
      <span className="text-xs text-stone-500 shrink-0">{label}</span>
      {value ? (
        <span className="text-xs font-medium text-stone-800 text-right">{value}</span>
      ) : (
        <span className="text-xs text-stone-300 italic">—</span>
      )}
    </div>
  );
}

function SectionHeader({ title, icon }: { title: string; icon: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 mb-2">
      <div className="text-stone-400">{icon}</div>
      <h3 className="text-[11px] font-semibold uppercase tracking-wider text-stone-500">{title}</h3>
    </div>
  );
}

export function Sidebar({ data, progress, className, highlight = false }: SidebarProps) {
  const booking = data.booking;
  const appointmentStr =
    booking?.display ??
    (data.appointment
      ? [data.appointment.preferred_days?.join(", "), data.appointment.preferred_time].filter(Boolean).join(" – ") || null
      : null);

  const missingFields: string[] = [];
  if (!data.name) missingFields.push(FIELD_LABELS.name);
  if (!data.space_info) missingFields.push(FIELD_LABELS.space);
  if (!data.style_preference) missingFields.push(FIELD_LABELS.style);
  if (!data.special_wishes?.length) missingFields.push(FIELD_LABELS.wishes);
  if (!data.budget) missingFields.push(FIELD_LABELS.budget);
  // E-mail is entered in the calendar form together with the appointment
  if (!booking) missingFields.push(FIELD_LABELS.appointment);
  else if (!data.contact_email) missingFields.push(FIELD_LABELS.email);

  const totalFields = 6;

  return (
    <aside
      className={cn(
        "w-[360px] shrink-0 border-l border-stone-200 bg-white flex-col overflow-y-auto transition-all duration-700",
        highlight && "ring-2 ring-inset ring-amber-400/50 bg-amber-50/30",
        className
      )}
    >
      <div className="p-5 space-y-5">
        <div>
          <h2
            className={cn(
              "text-base font-semibold transition-colors duration-700",
              highlight ? "text-amber-700" : "text-stone-900"
            )}
          >
            Ihre Anfrage
          </h2>
          <p className="text-[11px] text-stone-400 mt-0.5">
            {totalFields - missingFields.length} von {totalFields} Angaben erfasst ({formatPercent(progress)})
          </p>
        </div>

        <Separator className="bg-stone-100" />

        <div>
          <SectionHeader
            title={SECTION_TITLES.kitchen}
            icon={
              <svg className="size-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round"><path d="M3 9h18v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9Z"/><path d="M3 9V7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2"/></svg>
            }
          />
          <DataField label={FIELD_LABELS.space} value={data.space_info} />
          <DataField label={FIELD_LABELS.style} value={data.style_preference} />
          <DataField label={FIELD_LABELS.wishes} value={data.special_wishes?.length ? data.special_wishes.join(", ") : null} />
          <DataField label={FIELD_LABELS.budget} value={data.budget} />
        </div>

        <Separator className="bg-stone-100" />

        <div>
          <SectionHeader
            title={SECTION_TITLES.appointmentContact}
            icon={
              <svg className="size-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round"><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/></svg>
            }
          />
          <DataField label={FIELD_LABELS.name} value={data.name} />
          <DataField label={FIELD_LABELS.email} value={data.contact_email} />
          <DataField label={FIELD_LABELS.appointment} value={appointmentStr} />
          {booking && (
            <div className="mt-2 flex items-center gap-1.5 rounded-lg bg-emerald-50 px-2.5 py-1.5">
              <svg className="size-3 shrink-0 text-emerald-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round"><path d="M20 6 9 17l-5-5"/></svg>
              <span className="text-[11px] font-medium text-emerald-700">Termin verbindlich gebucht</span>
            </div>
          )}
        </div>

        {missingFields.length > 0 && (
          <>
            <Separator className="bg-stone-100" />
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-400 mb-2">Noch offen</p>
              <div className="flex flex-wrap gap-1.5">
                {missingFields.map((f) => (
                  <Badge key={f} variant="outline" className="text-[10px] text-stone-400 border-stone-200 font-normal">
                    {f}
                  </Badge>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
    </aside>
  );
}
