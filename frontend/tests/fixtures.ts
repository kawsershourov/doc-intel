import type { DocumentSummary } from "../src/lib/api";

export function doc(over: Partial<DocumentSummary> = {}): DocumentSummary {
  return {
    id: crypto.randomUUID(), filename: "batch.pdf", file_type: "pdf", size_bytes: 52_000, status: "completed",
    error_code: null, error_message: null, page_count: 4, processed_pages: 4, progress: 1, attempts: 1,
    warnings: [], invoice_count: 3, needs_review_count: 1, created_at: "2026-12-06T09:00:00Z",
    updated_at: "2026-12-06T09:00:05Z", completed_at: "2026-12-06T09:00:05Z", ...over,
  };
}
