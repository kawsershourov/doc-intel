"use client";

import { useState } from "react";

import type { Finding, FindingKind } from "../lib/api";

export const KIND_LABELS: Record<FindingKind, string> = {
  matched: "matched",
  field_mismatch: "with different values",
  missing_in_right: "only on the left",
  missing_in_left: "only on the right",
  duplicate_in_left: "duplicated on the left",
  duplicate_in_right: "duplicated on the right",
};
const ROW_LABELS: Record<FindingKind, string> = {
  matched: "Matched",
  field_mismatch: "Values differ",
  missing_in_right: "Missing on the right",
  missing_in_left: "Missing on the left",
  duplicate_in_left: "Duplicate on the left",
  duplicate_in_right: "Duplicate on the right",
};
const ORDER: FindingKind[] = ["field_mismatch", "missing_in_right", "missing_in_left", "duplicate_in_left", "duplicate_in_right", "matched"];
const TONE: Record<FindingKind, string> = {
  matched: "text-done", field_mismatch: "text-failed", missing_in_right: "text-review", missing_in_left: "text-review",
  duplicate_in_left: "text-review", duplicate_in_right: "text-review",
};

type Filter = FindingKind | "problems";

export function FindingsTable({ findings, summary }: { findings: Finding[]; summary: Record<FindingKind, number> }) {
  const [filter, setFilter] = useState<Filter>("problems");
  const shown = findings
    .filter((f) => (filter === "problems" ? f.kind !== "matched" : f.kind === filter))
    .sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2" aria-label="Filter findings">
        {ORDER.map((k) => (
          <button
            key={k}
            type="button"
            data-testid={`summary-${k}`}
            aria-pressed={filter === k}
            onClick={() => setFilter(filter === k ? "problems" : k)}
            className={`rounded border px-3 py-1.5 text-sm ${
              filter === k ? "border-carbon bg-carbon-wash" : "border-rule-strong bg-sheet hover:border-carbon"
            }`}
          >
            <span className={`mr-1 text-lg font-semibold ${summary[k] ? TONE[k] : "text-ink-faint"}`}>{summary[k] ?? 0}</span>
            <span className="text-ink-soft">{KIND_LABELS[k]}</span>
          </button>
        ))}
      </div>

      {shown.length === 0 ? (
        <p className="rounded-md border border-rule bg-sheet px-5 py-6 text-done">
          {filter === "problems" ? "Every invoice matched. The two sides agree." : "No findings of this kind."}
        </p>
      ) : (
        <div className="relative overflow-x-auto rounded-md border border-rule bg-sheet">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-rule text-xs text-ink-faint">
              <tr>
                <th scope="col" className="px-4 py-2.5 font-medium">Invoice</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Finding</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Field</th>
                <th scope="col" className="px-4 py-2.5 text-right font-medium">Left</th>
                <th scope="col" className="px-4 py-2.5 text-right font-medium">Right</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rule">
              {shown.map((f, i) => (
                <tr key={i}>
                  <td className="px-4 py-2.5 font-medium">{f.invoice_number ?? "No number"}</td>
                  <td className={`px-4 py-2.5 ${TONE[f.kind]}`}>{ROW_LABELS[f.kind]}</td>
                  <td className="px-4 py-2.5 text-ink-soft">{f.field?.replace("_", " ") ?? ""}</td>
                  <td className="px-4 py-2.5 text-right">{f.left_value ?? ""}</td>
                  <td className="px-4 py-2.5 text-right">{f.right_value ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
