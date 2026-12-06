import type { ProcessingEvent } from "../lib/api";
import { formatTime } from "../lib/format";

const STAGE_NAMES: Record<string, string> = {
  detect: "Identified file type", extract_text: "Read text and ran OCR", segment: "Split into invoices",
  extract_fields: "Extracted fields", validate: "Checked the numbers", index: "Indexed for search",
};

export function EventTimeline({ events }: { events: ProcessingEvent[] }) {
  if (!events.length) return <p className="text-sm text-ink-faint">Nothing has run yet.</p>;
  return (
    <ol className="relative space-y-2 border-l border-rule pl-5 text-sm">
      {events.map((e, i) => (
        <li key={i} className="relative">
          <span
            aria-hidden
            className={`absolute -left-[25px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-sheet ${
              e.status === "failed" ? "bg-failed" : "bg-done"
            }`}
          />
          <span className={e.status === "failed" ? "font-medium text-failed" : "text-ink"}>
            {STAGE_NAMES[e.stage] ?? e.stage}
            {e.status === "failed" && " failed"}
          </span>
          <span className="ml-2 text-ink-faint">
            {e.duration_ms !== null && `${e.duration_ms.toLocaleString("en-US")} ms, `}
            {formatTime(e.created_at)}
          </span>
          {e.message && <span className="block text-xs text-ink-soft">{e.message}</span>}
        </li>
      ))}
    </ol>
  );
}
