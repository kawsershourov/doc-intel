"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  ApiError, getMetrics, listDocuments, reprocess, reprocessFailed, uploadDocuments, type DocumentSummary, type Page, type UploadResult,
} from "../lib/api";
import { DocumentTable } from "./DocumentTable";
import { MetricsStrip } from "./MetricsStrip";
import { UploadDropzone } from "./UploadDropzone";

const POLL_MS = 2000;

export function DocumentsConsole() {
  const qc = useQueryClient();
  const [upload, setUpload] = useState<{ fraction: number; count: number } | null>(null);
  const [outcome, setOutcome] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const docs = useQuery({
    queryKey: ["documents"],
    queryFn: () => listDocuments({ page_size: 100 }),
    refetchInterval: (q) =>
      q.state.data?.items.some((d) => d.status === "queued" || d.status === "processing") ? POLL_MS : false,
  });
  const busy = docs.data?.items.some((d) => d.status === "queued" || d.status === "processing") ?? false;
  const metrics = useQuery({ queryKey: ["metrics"], queryFn: getMetrics, refetchInterval: busy ? POLL_MS : false });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["documents"] });
    qc.invalidateQueries({ queryKey: ["metrics"] });
  };
  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again.");

  const reprocessOne = useMutation({ mutationFn: reprocess, onSuccess: refresh, onError: fail });
  const reprocessAll = useMutation({ mutationFn: reprocessFailed, onSuccess: refresh, onError: fail });

  async function onFiles(files: File[]) {
    setError(null);
    setOutcome(null);
    setUpload({ fraction: 0, count: files.length });
    try {
      const result = await uploadDocuments(files, (fraction) => setUpload({ fraction, count: files.length }));
      setOutcome(result);
      // A list request started before the upload would otherwise be reused and answer with the old list.
      await qc.cancelQueries({ queryKey: ["documents"] });
      const added = new Set(result.documents.map((d) => d.id));
      qc.setQueryData<Page<DocumentSummary>>(["documents"], (old) =>
        old && { ...old, items: [...result.documents, ...old.items.filter((d) => !added.has(d.id))], total: old.total + added.size });
      refresh();
    } catch (e) {
      fail(e);
    } finally {
      setUpload(null);
    }
  }

  const failedCount = docs.data?.items.filter((d) => d.status === "failed").length ?? 0;

  return (
    <div className="space-y-8">
      <section aria-labelledby="upload-heading" className="space-y-3">
        <h1 id="upload-heading" className="text-3xl font-semibold tracking-tight">Documents</h1>
        <p className="max-w-2xl text-ink-soft">
          Invoices are read, checked and filed as soon as they arrive. Anything that needs a person ends up in Review.
        </p>
        <UploadDropzone onFiles={onFiles} disabled={!!upload} />
        {upload && (
          <div className="flex items-center gap-3 text-sm text-ink-soft" aria-live="polite">
            <span>Uploading {upload.count} {upload.count === 1 ? "file" : "files"}</span>
            <span className="h-1.5 w-48 overflow-hidden rounded-full bg-rule">
              <span className="block h-full bg-carbon" style={{ width: `${Math.round(upload.fraction * 100)}%` }} />
            </span>
            <span>{Math.round(upload.fraction * 100)}%</span>
          </div>
        )}
        {outcome && (
          <div aria-live="polite" className="text-sm">
            {outcome.documents.length > 0 && (
              <p className="text-done">
                {outcome.documents.length} {outcome.documents.length === 1 ? "file" : "files"} queued for processing.
              </p>
            )}
            {outcome.rejected.map((r) => (
              <p key={r.filename + r.code} className="text-failed">
                <span className="font-medium">{r.filename}</span> was not accepted: {r.message}
              </p>
            ))}
          </div>
        )}
        {error && <p role="alert" className="text-sm text-failed">{error}</p>}
      </section>

      <section aria-label="Summary" className="border-y border-rule">
        <MetricsStrip metrics={metrics.data} />
      </section>

      <section aria-labelledby="queue-heading" className="space-y-3">
        <div className="flex items-end justify-between gap-4">
          <h2 id="queue-heading" className="text-xl font-semibold tracking-tight">
            Processing queue
            {busy && <span className="ml-3 text-sm font-normal text-carbon">Updating every 2 seconds</span>}
          </h2>
          {failedCount > 0 && (
            <button
              type="button"
              onClick={() => reprocessAll.mutate()}
              disabled={reprocessAll.isPending}
              className="rounded bg-carbon px-3 py-1.5 text-sm font-medium text-white hover:bg-carbon-deep disabled:opacity-50"
            >
              Reprocess {failedCount} failed
            </button>
          )}
        </div>
        {docs.isError ? (
          <p role="alert" className="rounded-md border border-failed/30 bg-sheet px-6 py-6 text-failed">
            The document list could not be loaded: {(docs.error as Error).message}. Check that the API is running on
            port 8000, then reload.
          </p>
        ) : docs.isPending ? (
          <p className="text-ink-faint">Loading documents…</p>
        ) : (
          <DocumentTable
            documents={docs.data.items}
            onReprocess={(id) => reprocessOne.mutate(id)}
            reprocessingId={reprocessOne.isPending ? reprocessOne.variables : null}
          />
        )}
      </section>
    </div>
  );
}
