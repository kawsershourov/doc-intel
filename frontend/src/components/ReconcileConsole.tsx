"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, listDocuments, reconcile, type DocumentSummary } from "../lib/api";
import { formatTime } from "../lib/format";
import { FindingsTable } from "./FindingsTable";

function SidePicker({ name, hint, docs, selected, blocked, onToggle }: {
  name: string; hint: string; docs: DocumentSummary[]; selected: Set<string>; blocked: Set<string>; onToggle: (id: string) => void;
}) {
  return (
    <fieldset className="rounded-md border border-rule bg-sheet p-4">
      <legend className="px-1 font-semibold">{name}</legend>
      <p className="mb-2 text-sm text-ink-faint">{hint}</p>
      <div className="max-h-72 space-y-1 overflow-y-auto">
        {docs.map((d) => (
          <label key={d.id} className={`flex items-center gap-2.5 rounded px-2 py-1 text-sm ${blocked.has(d.id) ? "opacity-40" : "hover:bg-paper"}`}>
            <input type="checkbox" checked={selected.has(d.id)} disabled={blocked.has(d.id)} onChange={() => onToggle(d.id)}
              className="accent-carbon" />
            <span className="flex-1 truncate">{d.filename}</span>
            <span className="shrink-0 text-xs text-ink-faint">
              {d.invoice_count} inv., {formatTime(d.created_at)}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function ReconcileConsole() {
  const docs = useQuery({ queryKey: ["documents", "completed"], queryFn: () => listDocuments({ status: "completed", page_size: 200 }) });
  const [left, setLeft] = useState<Set<string>>(new Set());
  const [right, setRight] = useState<Set<string>>(new Set());
  const run = useMutation({ mutationFn: reconcile });

  const toggle = (set: Set<string>, update: (s: Set<string>) => void) => (id: string) => {
    const next = new Set(set);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    update(next);
  };

  const available = (docs.data?.items ?? []).filter((d) => d.invoice_count > 0);

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <h1 className="text-3xl font-semibold tracking-tight">Reconcile</h1>
        <p className="max-w-2xl text-ink-soft">
          Compare invoices from two sets of documents, such as supplier PDFs against your Excel ledger. Invoices are
          paired by number and supplier, then their dates, amounts and currency are compared.
        </p>
      </div>

      {docs.isError ? (
        <p role="alert" className="text-failed">Documents could not be loaded: {(docs.error as Error).message}</p>
      ) : docs.isPending ? (
        <p className="text-ink-faint">Loading documents…</p>
      ) : available.length < 2 ? (
        <p className="rounded-md border border-rule bg-sheet px-6 py-8 text-ink-soft">
          You need at least two processed documents with invoices. Upload them on the Documents page first.
        </p>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-2">
            <SidePicker name="Left side" hint="For example, the invoices you received" docs={available} selected={left}
              blocked={right} onToggle={toggle(left, setLeft)} />
            <SidePicker name="Right side" hint="For example, your accounting export" docs={available} selected={right}
              blocked={left} onToggle={toggle(right, setRight)} />
          </div>
          <div className="flex items-center gap-4">
            <button type="button" disabled={!left.size || !right.size || run.isPending}
              onClick={() => run.mutate({ left_document_ids: [...left], right_document_ids: [...right] })}
              className="rounded bg-carbon px-5 py-2 font-medium text-white hover:bg-carbon-deep disabled:bg-rule-strong">
              Run reconciliation
            </button>
            {(!left.size || !right.size) && <span className="text-sm text-ink-faint">Pick at least one document on each side.</span>}
            {run.isError && (
              <span role="alert" className="text-sm text-failed">
                {run.error instanceof ApiError ? run.error.message : "The reconciliation did not run."}
              </span>
            )}
          </div>
        </>
      )}

      {run.data && (
        <section aria-labelledby="findings-heading" className="space-y-3">
          <h2 id="findings-heading" className="text-xl font-semibold tracking-tight">Findings</h2>
          <FindingsTable key={run.data.id} findings={run.data.findings} summary={run.data.summary} />
        </section>
      )}
    </div>
  );
}
