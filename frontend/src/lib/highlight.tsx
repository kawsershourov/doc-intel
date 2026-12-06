import type { ReactNode } from "react";

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Wrap each query term found in `text` in <mark>, as React nodes (no HTML injection). */
export function highlight(text: string, query: string): ReactNode[] {
  const terms = query.split(/\s+/).filter(Boolean).map(escape);
  if (!terms.length) return [text];
  const re = new RegExp(`(${terms.join("|")})`, "gi");
  return text.split(re).map((part, i) =>
    i % 2 === 1 ? <mark key={i} className="rounded-sm bg-carbon-wash px-0.5 text-carbon-deep">{part}</mark> : part,
  );
}
