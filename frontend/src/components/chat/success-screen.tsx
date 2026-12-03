"use client";

import { Button } from "@/components/ui/button";

interface SuccessScreenProps {
  onNewSession: () => void;
}

export function SuccessScreen({ onNewSession }: SuccessScreenProps) {
  return (
    <main className="flex flex-1 items-center justify-center p-8 animate-in fade-in zoom-in-95 duration-500">
      <div className="w-full max-w-md text-center space-y-8">
        <div className="mx-auto flex size-20 items-center justify-center rounded-full bg-green-50 ring-1 ring-green-100">
          <svg className="size-10 text-green-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round">
            <path d="M20 6 9 17l-5-5" />
          </svg>
        </div>

        <div className="space-y-3">
          <h2 className="text-2xl font-semibold tracking-tight text-stone-900">
            Anfrage erfolgreich gesendet
          </h2>
          <p className="text-sm text-stone-500 leading-relaxed max-w-sm mx-auto">
            Vielen Dank für Ihr Interesse an unserem Küchenstudio! Ihre Anfrage
            ist bei unseren Küchenexperten angekommen. Die Terminbestätigung
            erhalten Sie per E-Mail von unserem Kalender. Wir freuen uns auf das
            Gespräch mit Ihnen.
          </p>
        </div>

        <Button
          onClick={onNewSession}
          size="lg"
          className="rounded-full bg-stone-900 hover:bg-stone-800 px-8"
        >
          Neue Anfrage starten
        </Button>
      </div>
    </main>
  );
}
