"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, useSyncExternalStore } from "react";

import { ApiError, getDocument, getResults, patchInvoice, reprocess, type CorrectionBody } from "../lib/api";
import { formatBytes } from "../lib/format";
import { CorrectionHistory } from "./CorrectionHistory";
import { EventTimeline } from "./EventTimeline";
import { FilePreview } from "./FilePreview";
import { InvoiceEditor } from "./InvoiceEditor";
import { StatusBadge } from "./StatusBadge";

const REVIEWER_KEY = "invoice-desk.reviewer";
const REVIEWER_EVENT = "invoice-desk:reviewer";

/** The reviewer's name lives in localStorage so the audit trail is signed without a login. */
function useReviewer(): [string, (v: string) => void] {
  const value = useSyncExternalStore(
    (cb) => {
      window.addEventListener(REVIEWER_EVENT, cb);
      window.addEventListener("storage", cb);
      return () => {
        window.removeEventListener(REVIEWER_EVENT, cb);
        window.removeEventListener("storage", cb);
      };
    },
    () => window.localStorage.getItem(REVIEWER_KEY) ?? "reviewer",
    () => "reviewer",
  );
  const set = (v: string) => {
    window.localStorage.setItem(REVIEWER_KEY, v);
    window.dispatchEvent(new Event(REVIEWER_EVENT));
  };
  return [value, set];
}

export function DocumentInspector() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [reviewer, setReviewer] = useReviewer();
  const [errors, setErrors] = useState<Record<string, string | null>>({});

  const doc = useQuery({
    queryKey: ["document", id],
    queryFn: () => getDocument(id),
    refetchInterval: (q) => (q.state.data && ["queued", "processing"].includes(q.state.data.status) ? 2000 : false),
  });
  const done = doc.data?.status === "completed";
  const results = useQuery({ queryKey: ["results", id], queryFn: () => getResults(id), enabled: done });

  const save = useMutation({
    mutationFn: ({ invoiceId, body }: { invoiceId: string; body: CorrectionBody }) =>
      patchInvoice(invoiceId, { ...body, corrected_by: reviewer.trim() || "reviewer" }),
    onSuccess: (_, v) => {
      setErrors((e) => ({ ...e, [v.invoiceId]: null }));
      qc.invalidateQueries({ queryKey: ["results", id] });
      qc.invalidateQueries({ queryKey: ["documents"] });
    },
    onError: (e, v) => setErrors((x) => ({ ...x, [v.invoiceId]: e instanceof ApiError ? e.message : "The change was not saved." })),
  });
  const rerun = useMutation({
    mutationFn: () => reprocess(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["document", id] }),
  });

  if (doc.isError) {
    const notFound = doc.error instanceof ApiError && doc.error.status === 404;
    return (
      <p role="alert" className="text-failed">
        {notFound ? "This document does not exist. It may have been removed." : `The document could not be loaded: ${(doc.error as Error).message}`}{" "}
        <Link href="/" className="underline">Back to documents</Link>
      </p>
    );
  }
  if (!doc.data) return <p className="text-ink-faint">Loading document…</p>;
  const d = doc.data;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/" className="text-sm text-ink-soft hover:text-carbon">Documents</Link>
        <div className="mt-1 flex flex-wrap items-center gap-4">
          <h1 className="text-3xl font-semibold tracking-tight break-all">{d.filename}</h1>
          <StatusBadge status={d.status} needsReview={d.needs_review_count} />
        </div>
        <p className="mt-1 text-sm text-ink-soft">
          {d.file_type.toUpperCase()}, {formatBytes(d.size_bytes)}
          {d.page_count ? `, ${d.page_count.toLocaleString("en-US")} ${d.page_count === 1 ? "page" : "pages"}` : ""}
          {done && `, ${d.invoice_count} ${d.invoice_count === 1 ? "invoice" : "invoices"}`}
          {d.attempts > 1 && `, processed ${d.attempts} times`}
        </p>
        {d.status === "failed" && (
          <div role="alert" className="mt-3 flex flex-wrap items-center gap-4 rounded-md border border-failed/30 bg-failed/5 px-4 py-3">
            <p className="text-sm text-failed">
              <code className="font-semibold">{d.error_code}</code> {d.error_message}
            </p>
            <button type="button" onClick={() => rerun.mutate()} disabled={rerun.isPending}
              className="rounded border border-failed/50 px-3 py-1 text-sm font-medium text-failed hover:bg-failed/10 disabled:opacity-50">
              Reprocess
            </button>
            {rerun.isError && (
              <p className="basis-full text-sm text-failed">
                Reprocess was refused: {rerun.error instanceof ApiError ? rerun.error.message : "the server could not be reached."}
              </p>
            )}
          </div>
        )}
        {d.warnings.length > 0 && (
          <details className="mt-2 text-sm text-review">
            <summary className="cursor-pointer">{d.warnings.length} processing {d.warnings.length === 1 ? "warning" : "warnings"}</summary>
            <ul className="mt-1 list-disc pl-5">{d.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
          </details>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <div className="lg:sticky lg:top-4 lg:self-start">
          <FilePreview doc={d} />
        </div>

        <section aria-labelledby="invoices-heading" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="invoices-heading" className="text-xl font-semibold tracking-tight">Extracted invoices</h2>
            <label className="flex items-center gap-2 text-sm text-ink-soft">
              Sign corrections as
              <input value={reviewer} maxLength={120}
                onChange={(e) => setReviewer(e.target.value)}
                className="w-36 rounded border border-rule-strong bg-sheet px-2 py-1 text-ink" />
            </label>
          </div>
          {!done ? (
            <p className="rounded-md border border-rule bg-sheet px-5 py-6 text-ink-soft">
              {d.status === "failed" ? "Nothing was extracted because processing failed." : "Extraction results appear here when processing finishes."}
            </p>
          ) : results.isPending ? (
            <p className="text-ink-faint">Loading results…</p>
          ) : !results.data?.invoices.length ? (
            <p className="rounded-md border border-rule bg-sheet px-5 py-6 text-ink-soft">No invoices were found in this document.</p>
          ) : (
            results.data.invoices.map((inv) => (
              <article key={inv.id} className="space-y-3 rounded-md border border-rule bg-sheet p-5">
                <InvoiceEditor
                  key={inv.updated_at}
                  invoice={inv}
                  saving={save.isPending && save.variables?.invoiceId === inv.id}
                  error={errors[inv.id]}
                  onSave={(body) => save.mutateAsync({ invoiceId: inv.id, body }).catch(() => undefined)}
                />
                <CorrectionHistory invoiceId={inv.id} version={inv.updated_at} />
              </article>
            ))
          )}
        </section>
      </div>

      <section aria-labelledby="history-heading" className="space-y-3">
        <h2 id="history-heading" className="text-xl font-semibold tracking-tight">Processing history</h2>
        <EventTimeline events={d.events} />
      </section>
    </div>
  );
}
