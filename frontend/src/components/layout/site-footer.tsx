"use client";

import { useEffect } from "react";
import { LEGAL } from "@/lib/texts";

/** Slim footer with the legal links required on every view. */
export function SiteFooter() {
  useEffect(() => {
    if (!LEGAL.imprintUrl || !LEGAL.privacyUrl) {
      // Developer hint only (not UI text)
      console.warn("[Legal] NEXT_PUBLIC_IMPRINT_URL/_PRIVACY_URL missing, links hidden");
    }
  }, []);

  if (!LEGAL.imprintUrl && !LEGAL.privacyUrl) return null;

  return (
    <footer className="flex shrink-0 items-center justify-center gap-4 border-t border-stone-200 bg-white px-4 py-1.5 text-[11px] text-stone-500">
      {LEGAL.imprintUrl && (
        <a
          href={LEGAL.imprintUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="hover:text-stone-900 hover:underline"
        >
          {LEGAL.imprintLabel}
        </a>
      )}
      {LEGAL.privacyUrl && (
        <a
          href={LEGAL.privacyUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="hover:text-stone-900 hover:underline"
        >
          {LEGAL.privacyLabel}
        </a>
      )}
    </footer>
  );
}
