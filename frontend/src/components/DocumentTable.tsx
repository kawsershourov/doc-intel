import Link from "next/link";

import type { DocumentSummary } from "../lib/api";
import { formatBytes, formatTime } from "../lib/format";
import { StatusBadge } from "./StatusBadge";

interface Props {
  documents: DocumentSummary[];
  onReprocess: (id: string) => void;
  reprocessingId?: string | null;
}

function Progress({ d }: { d: DocumentSummary }) {
  if (d.status === "queued") return <span className="text-ink-faint">Waiting for a worker</span>;
  if (d.status === "failed") {
    return (
      <span className="block max-w-xs">
        <code className="text-xs font-semibold text-failed">{d.error_code}</code>
        {d.error_message && <span className="block truncate text-xs text-ink-soft" title={d.error_message}>{d.error_message}</span>}
      </span>
    );
  }
  const total = d.page_count ?? 0;
  const pct = Math.round((d.status === "completed" ? 1 : d.progress) * 100);
  return (
    <span className="block w-44">
      <span
        role="progressbar"
        aria-label={`${d.filename} progress`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
        className="block h-1.5 overflow-hidden rounded-full bg-rule"
      >
        <span
          className={`block h-full rounded-full transition-[width] duration-500 ${d.status === "completed" ? "bg-done" : "bg-carbon"}`}
          style={{ width: `${pct}%` }}
        />
      </span>
      <span className="mt-1 block text-xs text-ink-soft">
        {total ? `${d.processed_pages.toLocaleString("en-US")} / ${total.toLocaleString("en-US")} pages` : "Reading file"}
      </span>
    </span>
  );
}

export function DocumentTable({ documents, onReprocess, reprocessingId }: Props) {
  if (!documents.length) {
    return (
      <p className="rounded-md border border-rule bg-sheet px-6 py-10 text-center text-ink-soft">
        No documents yet. Add files above and they will appear here as they are processed.
      </p>
    );
  }
  return (
    <div className="relative overflow-x-auto rounded-md border border-rule bg-sheet">
      <table className="w-full text-left">
        <thead className="border-b border-rule text-xs text-ink-faint">
          <tr>
            <th scope="col" className="px-4 py-2.5 font-medium">File</th>
            <th scope="col" className="px-4 py-2.5 font-medium">Status</th>
            <th scope="col" className="px-4 py-2.5 font-medium">Progress</th>
            <th scope="col" className="px-4 py-2.5 text-right font-medium">Invoices</th>
            <th scope="col" className="px-4 py-2.5 font-medium">Uploaded</th>
            <th scope="col" className="px-4 py-2.5"><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-rule">
          {documents.map((d) => (
            <tr key={d.id} className="align-middle hover:bg-paper/60">
              <td className="px-4 py-3">
                <Link href={`/documents/${d.id}`} className="font-medium text-ink underline-offset-2 hover:text-carbon hover:underline">
                  {d.filename}
                </Link>
                <span className="block text-xs text-ink-faint">
                  {d.file_type.toUpperCase()}, {formatBytes(d.size_bytes)}
                  {d.attempts > 1 && `, attempt ${d.attempts}`}
                </span>
              </td>
              <td className="px-4 py-3">
                <StatusBadge status={d.status} needsReview={d.needs_review_count} />
              </td>
              <td className="px-4 py-3"><Progress d={d} /></td>
              <td className="px-4 py-3 text-right font-medium">{d.status === "completed" ? d.invoice_count : "—"}</td>
              <td className="px-4 py-3 text-ink-soft">{formatTime(d.created_at)}</td>
              <td className="px-4 py-3 text-right">
                {d.status === "failed" && (
                  <button
                    type="button"
                    onClick={() => onReprocess(d.id)}
                    disabled={reprocessingId === d.id}
                    className="rounded border border-rule-strong px-3 py-1 text-sm font-medium text-ink hover:border-carbon hover:text-carbon disabled:opacity-50"
                  >
                    {reprocessingId === d.id ? "Reprocessing…" : "Reprocess"}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
