import type { Issue } from "../lib/api";

export function IssueList({ issues }: { issues: Issue[] }) {
  if (!issues.length) {
    return <p className="text-sm text-done">All checks passed.</p>;
  }
  const sorted = [...issues].sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "error" ? -1 : 1));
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
