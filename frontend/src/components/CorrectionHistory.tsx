"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { listCorrections } from "../lib/api";
import { formatTime } from "../lib/format";

const show = (v: unknown) => (v === null || v === undefined ? "empty" : Array.isArray(v) ? `${v.length} lines` : String(v));

export function CorrectionHistory({ invoiceId, version }: { invoiceId: string; version: string }) {
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["corrections", invoiceId, version], queryFn: () => listCorrections(invoiceId), enabled: open });
  return (
    <details onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)} className="text-sm">
      <summary className="cursor-pointer text-ink-soft hover:text-ink">Correction history</summary>
      {q.data && !q.data.length && <p className="mt-2 text-ink-faint">No manual corrections yet.</p>}
      {q.data && q.data.length > 0 && (
        <table className="mt-2 w-full text-xs">
          <tbody className="divide-y divide-rule">
            {q.data.map((c, i) => (
              <tr key={i}>
                <td className="py-1 pr-2 font-medium">{c.field}</td>
                <td className="py-1 pr-2 text-ink-soft"><del>{show(c.old_value)}</del> to {show(c.new_value)}</td>
                <td className="py-1 pr-2">{c.corrected_by}</td>
                <td className="py-1 text-right text-ink-faint">{formatTime(c.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </details>
  );
}
