import type { FieldValue } from "../lib/api";

export const LOW_CONFIDENCE = 0.7;

export function ConfidenceChip({ name, field }: { name: string; field?: FieldValue }) {
  if (!field || field.value === null || field.value === undefined) {
    return (
      <span data-field={name} data-tone="none" className="rounded-sm bg-rule px-1.5 text-xs text-ink-soft">
        Not found
      </span>
    );
  }
  const low = field.confidence < LOW_CONFIDENCE;
  const manual = field.evidence === "manual correction";
  const title = manual ? "Corrected by a reviewer" : field.evidence ? `Evidence: “${field.evidence}”` : "No evidence quoted";
  return (
    <span
      data-field={name}
      data-tone={low ? "low" : "ok"}
      title={title}
      className={`cursor-help rounded-sm px-1.5 text-xs font-medium ${
        low ? "bg-review/15 text-review" : manual ? "bg-carbon-wash text-carbon-deep" : "bg-done/10 text-done"
      }`}
    >
      {manual ? "Edited" : `${Math.round(field.confidence * 100)}%`}
    </span>
  );
}
