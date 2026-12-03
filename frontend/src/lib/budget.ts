import { formatEuro } from "./format";

/** The upper end of the slider means "this much or more". */
export function formatBound(value: number, max: number): string {
  return value >= max ? `${formatEuro(max)} +` : formatEuro(value);
}

/** Text sent to Clara as the customer's answer, e.g. "10.000 € bis 20.000 €". */
export function describeBudget(
  [lo, hi]: [number, number],
  { min, max }: { min: number; max: number }
): string {
  if (lo <= min && hi >= max) return "Mein Budget ist noch offen";
  if (hi <= min) return "Mein Budget ist noch offen";
  if (lo >= max) return `über ${formatEuro(max)}`;
  if (hi >= max) return `ab ${formatEuro(lo)}`;
  if (lo <= min) return `bis ${formatEuro(hi)}`;
  if (lo === hi) return `ungefähr ${formatEuro(lo)}`;
  return `${formatEuro(lo)} bis ${formatEuro(hi)}`;
}
