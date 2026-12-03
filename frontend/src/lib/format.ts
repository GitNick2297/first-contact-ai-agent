/** German (de-DE) formatting — fixed locale, independent of the browser. */

const LOCALE = "de-DE";

const euro = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});

/** 15000 → "15.000 €" */
export function formatEuro(value: number): string {
  return euro.format(value);
}

/** 42.5 → "43 %" */
export function formatPercent(value: number): string {
  return `${Math.round(value)} %`;
}

/** "Do." */
export function formatWeekdayShort(date: Date): string {
  return date.toLocaleDateString(LOCALE, { weekday: "short" });
}

/** "06.08." */
export function formatDayMonth(date: Date): string {
  return date.toLocaleDateString(LOCALE, { day: "2-digit", month: "2-digit" });
}

/** "Donnerstag, 6. August" */
export function formatLongDate(date: Date): string {
  return date.toLocaleDateString(LOCALE, {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

/** "9 Uhr" / "14:30 Uhr" — the spoken form, same as the backend's slot labels */
export function formatClock(date: Date): string {
  const h = date.getHours();
  const m = date.getMinutes();
  return m === 0 ? `${h} Uhr` : `${h}:${String(m).padStart(2, "0")} Uhr`;
}

/** "09:00" (24 h) */
export function formatTime(date: Date): string {
  return date.toLocaleTimeString(LOCALE, {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
}
