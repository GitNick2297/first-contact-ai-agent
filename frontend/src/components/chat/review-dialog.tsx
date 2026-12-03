"use client";

import type { CollectedData } from "@/types";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Separator } from "@/components/ui/separator";
import { Badge } from "@/components/ui/badge";
import { ACTIONS, BOOKED_BADGE, FIELD_LABELS, SECTION_TITLES } from "@/lib/texts";

interface ReviewDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  data: CollectedData;
  onSubmit: () => void;
  submitting: boolean;
}

function Field({ label, value }: { label: string; value: string | null }) {
  return (
    <div className="flex items-start justify-between gap-4 py-1.5">
      <span className="text-sm text-stone-500 shrink-0">{label}</span>
      <span className="text-sm font-medium text-stone-800 text-right">
        {value || <span className="text-stone-300 italic">—</span>}
      </span>
    </div>
  );
}

export function ReviewDialog({ open, onOpenChange, data, onSubmit, submitting }: ReviewDialogProps) {
  const appointmentStr =
    data.booking?.display ??
    (data.appointment
      ? [data.appointment.preferred_days?.join(", "), data.appointment.preferred_time].filter(Boolean).join(" – ") || null
      : null);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="text-lg">Zusammenfassung Ihrer Anfrage</DialogTitle>
          <DialogDescription>
            Bitte prüfen Sie Ihre Angaben, bevor Sie die Anfrage absenden.
          </DialogDescription>
        </DialogHeader>

        <div className="grid grid-cols-2 gap-x-8 gap-y-4 py-3">
          <div>
            <h4 className="text-[11px] font-semibold uppercase tracking-wider text-stone-400 mb-2">{SECTION_TITLES.kitchen}</h4>
            <Field label={FIELD_LABELS.space} value={data.space_info} />
            <Field label={FIELD_LABELS.style} value={data.style_preference} />
            <Field label={FIELD_LABELS.budget} value={data.budget} />
            <div className="flex items-start justify-between gap-4 py-1.5">
              <span className="text-sm text-stone-500 shrink-0">{FIELD_LABELS.wishes}</span>
              <div className="flex flex-wrap gap-1 justify-end">
                {data.special_wishes.length > 0 ? (
                  data.special_wishes.map((w) => (
                    <Badge key={w} variant="secondary" className="text-[10px]">{w}</Badge>
                  ))
                ) : (
                  <span className="text-sm text-stone-300 italic">—</span>
                )}
              </div>
            </div>
          </div>

          <div className="col-span-2">
            <Separator className="mb-4" />
            <h4 className="text-[11px] font-semibold uppercase tracking-wider text-stone-400 mb-2">{SECTION_TITLES.appointmentContact}</h4>
            <div className="grid grid-cols-2 gap-x-8">
              <div>
                <Field label={FIELD_LABELS.name} value={data.name} />
                <Field label={FIELD_LABELS.email} value={data.contact_email} />
              </div>
              <div>
                <Field label={FIELD_LABELS.appointment} value={appointmentStr} />
                {data.booking && (
                  <div className="flex items-center justify-end gap-1.5 pt-1">
                    <Badge className="bg-emerald-100 text-emerald-700 hover:bg-emerald-100 text-[10px]">
                      {BOOKED_BADGE}
                    </Badge>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        <DialogFooter className="gap-2 sm:gap-0">
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={submitting} className="rounded-full">
            Zurück zum Gespräch
          </Button>
          <Button onClick={onSubmit} disabled={submitting} className="rounded-full bg-stone-900 hover:bg-stone-800">
            {submitting ? (
              <span className="flex items-center gap-2">
                <span className="size-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                {ACTIONS.submitting}
              </span>
            ) : (
              ACTIONS.submitRequest
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
