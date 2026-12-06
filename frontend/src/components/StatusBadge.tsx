import type { DocumentStatus } from "../lib/api";

/**
 * Status as a rubber stamp: an outlined, slightly set-down mark, the way a clerk marks a paper invoice.
 * This is the one expressive element of the console; everything around it stays quiet.
 */
const STYLES: Record<DocumentStatus | "review", { label: string; className: string; tilt: string }> = {
  queued: { label: "Queued", className: "text-queued border-queued/60", tilt: "" },
  processing: { label: "Processing", className: "text-carbon border-carbon/70", tilt: "" },
  completed: { label: "Done", className: "text-done border-done/70", tilt: "-rotate-2" },
  failed: { label: "Failed", className: "text-failed border-failed/70", tilt: "rotate-2" },
  review: { label: "", className: "text-review border-review/70", tilt: "-rotate-1" },
};

export function StatusBadge({ status, needsReview = 0 }: { status: DocumentStatus; needsReview?: number }) {
  const key = status === "completed" && needsReview > 0 ? "review" : status;
  const style = STYLES[key];
  const label = key === "review" ? `${needsReview} to review` : style.label;
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-[3px] border-2 px-2 py-0.5 text-xs font-bold tracking-wide ${style.className} ${style.tilt}`}
      style={{ boxShadow: "inset 0 0 0 1px currentColor", outlineOffset: 0 }}
    >
      {status === "processing" && (
        <span aria-hidden className="h-1.5 w-1.5 animate-pulse rounded-full bg-current" />
      )}
      {label}
    </span>
  );
}
