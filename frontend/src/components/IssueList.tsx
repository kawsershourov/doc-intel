import type { Issue } from "../lib/api";

export function IssueList({ issues }: { issues: Issue[] }) {
  if (!issues.length) {
    return <p className="text-sm text-done">All checks passed.</p>;
  }
  // One line for all low-confidence fields: the per-field chips already carry the detail.
  const low = issues.filter((i) => i.code === "LOW_CONFIDENCE");
  const rest = issues.filter((i) => i.code !== "LOW_CONFIDENCE");
  const folded: Issue[] = low.length
    ? [...rest, {
        id: "low-confidence", code: "LOW_CONFIDENCE", severity: "warning", field: null,
        message: `Low confidence for ${low.length} ${low.length === 1 ? "field" : "fields"}: ${low
          .map((i) => (i.field ?? "").replaceAll("_", " ")).join(", ")}. Check them against the original.`,
      }]
    : rest;
  const sorted = [...folded].sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "error" ? -1 : 1));
  return (
    <ul className="space-y-1.5 text-sm">
      {sorted.map((i) => (
        <li key={i.id} className="flex gap-2.5">
          <span
            aria-label={i.severity === "error" ? "Error" : "Warning"}
            className={`mt-1.5 h-2 w-2 shrink-0 ${i.severity === "error" ? "rounded-none bg-failed" : "rounded-full bg-review"}`}
          />
          <span>
            <span className={i.severity === "error" ? "text-failed" : "text-ink"}>{i.message}</span>{" "}
            <code className="text-xs text-ink-faint">{i.code}</code>
          </span>
        </li>
      ))}
    </ul>
  );
}
