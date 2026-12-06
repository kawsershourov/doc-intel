import type { DocumentSummary } from "../src/lib/api";

export function doc(over: Partial<DocumentSummary> = {}): DocumentSummary {
  return {
    id: crypto.randomUUID(), filename: "batch.pdf", file_type: "pdf", size_bytes: 52_000, status: "completed",
    error_code: null, error_message: null, page_count: 4, processed_pages: 4, progress: 1, attempts: 1,
    warnings: [], invoice_count: 3, needs_review_count: 1, created_at: "2026-12-06T09:00:00Z",
    updated_at: "2026-12-06T09:00:05Z", completed_at: "2026-12-06T09:00:05Z", ...over,
  };
}

import type { FieldName, FieldValue, Invoice } from "../src/lib/api";

const fv = (value: string | null, confidence = 0.95, evidence: string | null = value): FieldValue =>
  ({ value, confidence: value === null ? 0 : confidence, evidence: value === null ? null : evidence });

export function invoice(over: Partial<Invoice> = {}, fields: Partial<Record<FieldName, FieldValue>> = {}): Invoice {
  const base: Record<FieldName, FieldValue> = {
    invoice_number: fv("INV-1001"), invoice_date: fv("2026-03-05"), supplier_name: fv("Acme Supplies Ltd"),
    customer_name: fv(null), subtotal: fv("100.00"), tax: fv("15.00"), total: fv("125.00", 0.6, "TOTAL 125.00"),
    currency: fv("USD"),
  };
  return {
    id: "11111111-1111-1111-1111-111111111111", document_id: "22222222-2222-2222-2222-222222222222",
    page_start: 1, page_end: 1, source: "anthropic", invoice_number: "INV-1001", invoice_date: "2026-03-05",
    supplier_name: "Acme Supplies Ltd", customer_name: null, subtotal: "100.00", tax: "15.00", total: "125.00",
    currency: "USD", fields: { ...base, ...fields }, needs_review: true, review_status: "pending",
    line_items: [
      { position: 0, description: "Paper A4", quantity: "2", unit_price: "25.00", amount: "50.00" },
      { position: 1, description: "Toner", quantity: "1", unit_price: "50.00", amount: "50.00" },
    ],
    issues: [
      { id: "i1", code: "TOTAL_MISMATCH", severity: "error", field: "total",
        message: "subtotal 100.00 + tax 15.00 = 115.00, but total is 125.00." },
      { id: "i2", code: "MISSING_FIELD", severity: "warning", field: "customer_name", message: "customer_name was not found." },
    ],
    updated_at: "2026-12-06T09:00:05Z", filename: "batch.pdf", ...over,
  };
}
