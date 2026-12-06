/**
 * Typed client for the Document Intelligence API.
 *
 * The API key is read from NEXT_PUBLIC_API_KEY, which ships it to the browser. That is acceptable for a
 * local demo only; a production deployment would put a server-side proxy or session auth in front.
 */

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const API_KEY = process.env.NEXT_PUBLIC_API_KEY ?? "dev-local-key";

export type DocumentStatus = "queued" | "processing" | "completed" | "failed";
export type Money = string; // Decimal values arrive as strings to keep exact cents

export interface ProcessingEvent {
  stage: string;
  status: string;
  message: string | null;
  duration_ms: number | null;
  created_at: string;
}

export interface DocumentSummary {
  id: string;
  filename: string;
  file_type: string;
  size_bytes: number;
  status: DocumentStatus;
  error_code: string | null;
  error_message: string | null;
  page_count: number | null;
  processed_pages: number;
  progress: number;
  attempts: number;
  warnings: string[];
  invoice_count: number;
  needs_review_count: number;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface DocumentDetail extends DocumentSummary {
  events: ProcessingEvent[];
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface RejectedFile {
  filename: string;
  code: string;
  message: string;
}

export interface UploadResult {
  documents: DocumentSummary[];
  rejected: RejectedFile[];
}

export interface FieldValue {
  value: string | null;
  confidence: number;
  evidence: string | null;
}

export interface Issue {
  id: string;
  code: string;
  severity: "error" | "warning";
  field: string | null;
  message: string;
}

export interface LineItem {
  position: number;
  description: string | null;
  quantity: string | null;
  unit_price: Money | null;
  amount: Money | null;
}

export const FIELD_NAMES = [
  "invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency",
] as const;
export type FieldName = (typeof FIELD_NAMES)[number];

export interface Invoice {
  id: string;
  document_id: string;
  page_start: number;
  page_end: number;
  source: string;
  invoice_number: string | null;
  invoice_date: string | null;
  supplier_name: string | null;
  customer_name: string | null;
  subtotal: Money | null;
  tax: Money | null;
  total: Money | null;
  currency: string | null;
  fields: Partial<Record<FieldName, FieldValue>> & { line_items?: unknown };
  needs_review: boolean;
  review_status: "pending" | "approved" | "corrected";
  line_items: LineItem[];
  issues: Issue[];
  updated_at: string;
  filename: string | null;
}

export interface DocumentResults {
  document: DocumentSummary;
  invoices: Invoice[];
}

export interface CorrectionBody {
  fields?: Partial<Record<FieldName, string | null>>;
  line_items?: { description: string | null; quantity: string | null; unit_price: string | null; amount: string | null }[];
  corrected_by?: string;
  approve?: boolean;
}

export interface Correction {
  field: string;
  old_value: unknown;
  new_value: unknown;
  corrected_by: string;
  created_at: string;
}

export type SearchMode = "keyword" | "semantic" | "hybrid";

export interface SearchParams {
  q?: string;
  mode?: SearchMode;
  supplier?: string;
  currency?: string;
  needs_review?: boolean;
  date_from?: string;
  date_to?: string;
  min_total?: string;
  max_total?: string;
  limit?: number;
}

export interface SearchHit {
  invoice_id: string;
  document_id: string;
  filename: string;
  invoice_number: string | null;
  supplier_name: string | null;
  invoice_date: string | null;
  total: Money | null;
  currency: string | null;
  needs_review: boolean;
  score: number;
  snippet: string;
}

export interface SearchResponse {
  mode: string;
  query: string;
  items: SearchHit[];
}

export interface Metrics {
  documents: {
    total: number;
    by_status: Partial<Record<DocumentStatus, number>>;
    success_rate: number | null;
    failure_rate: number | null;
    pages_processed: number;
  };
  invoices: { total: number; needs_review: number };
  stage_avg_ms: Record<string, number>;
}

export type FindingKind =
  | "matched" | "field_mismatch" | "missing_in_right" | "missing_in_left" | "duplicate_in_left" | "duplicate_in_right";

export interface Finding {
  kind: FindingKind;
  invoice_number: string | null;
  left_invoice_id: string | null;
  right_invoice_id: string | null;
  field: string | null;
  left_value: string | null;
  right_value: string | null;
}

export interface Reconciliation {
  id: string;
  created_at: string;
  left_document_ids: string[];
  right_document_ids: string[];
  summary: Record<FindingKind, number>;
  findings: Finding[];
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public body?: unknown) {
    super(message);
  }
}

function headers(extra?: HeadersInit): Headers {
  const h = new Headers(extra);
  h.set("X-API-Key", API_KEY);
  return h;
}

function detailOf(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((e) => (e && typeof e === "object" && "msg" in e ? String(e.msg) : String(e))).join("; ");
  }
  return fallback;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { ...init, headers: headers(init.headers) });
  const text = await res.text();
  const body = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, detailOf(body, `${res.status} ${res.statusText}`), body);
  return body as T;
}

function query(params: object): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

const json = (body: unknown): RequestInit => ({
  body: JSON.stringify(body),
  headers: { "Content-Type": "application/json" },
});

/** Upload with XHR so the caller can show byte-level progress (fetch has no upload progress). */
export function uploadDocuments(files: File[], onProgress?: (fraction: number) => void): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f, f.name));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}/api/documents`);
    xhr.setRequestHeader("X-API-Key", API_KEY);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    xhr.onerror = () => reject(new ApiError(0, "The API could not be reached. Is the backend running?"));
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        /* non-JSON error page */
      }
      // 422 with a body still carries the per-file rejection list
      if (xhr.status === 202 || (xhr.status === 422 && body && typeof body === "object" && "rejected" in body)) {
        resolve(body as UploadResult);
      } else {
        reject(new ApiError(xhr.status, detailOf(body, `Upload failed (${xhr.status})`), body));
      }
    };
    xhr.send(form);
  });
}

export const listDocuments = (params: { status?: string; needs_review?: boolean; q?: string; page?: number; page_size?: number } = {}) =>
  request<Page<DocumentSummary>>(`/api/documents${query(params)}`);
export const getDocument = (id: string) => request<DocumentDetail>(`/api/documents/${id}`);
export const getResults = (id: string) => request<DocumentResults>(`/api/documents/${id}/results`);
export interface PageText {
  page_no: number;
  text: string;
  method: "text" | "ocr" | "sheet";
  ocr_confidence: number | null;
}
export const getPages = (id: string) => request<PageText[]>(`/api/documents/${id}/pages`);
export const getInvoice = (id: string) => request<Invoice>(`/api/invoices/${id}`);
export const patchInvoice = (id: string, body: CorrectionBody) =>
  request<Invoice>(`/api/invoices/${id}`, { method: "PATCH", ...json(body) });
export const listCorrections = (id: string) => request<Correction[]>(`/api/invoices/${id}/corrections`);
export const listReview = (page = 1) => request<Page<Invoice>>(`/api/invoices${query({ needs_review: true, page })}`);
export const search = (params: SearchParams) => request<SearchResponse>(`/api/search${query(params)}`);
export const reprocess = (id: string) => request<DocumentSummary>(`/api/documents/${id}/reprocess`, { method: "POST" });
export const reprocessFailed = () => request<{ requeued: number }>(`/api/jobs/reprocess-failed`, { method: "POST" });
export const reconcile = (body: { left_document_ids: string[]; right_document_ids: string[] }) =>
  request<Reconciliation>(`/api/reconciliations`, { method: "POST", ...json(body) });
export const listReconciliations = () => request<Reconciliation[]>(`/api/reconciliations`);
export const getReconciliation = (id: string) => request<Reconciliation>(`/api/reconciliations/${id}`);
export const getMetrics = () => request<Metrics>(`/api/metrics`);

/** The original file needs the API key header, so it is fetched as a blob and shown via an object URL. */
export async function fetchFileBlob(id: string): Promise<Blob> {
  const res = await fetch(`${API_URL}/api/documents/${id}/file`, { headers: headers() });
  if (!res.ok) throw new ApiError(res.status, `Could not load the original file (${res.status}).`);
  return res.blob();
}
