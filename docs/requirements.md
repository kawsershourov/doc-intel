# Requirements traceability

Each requirement from the assignment (Task 1.3) points to where it is built and how it is verified. Measurable acceptance criteria for each area are in `specs/01…08`. The record of what was run, and what passed, failed or stayed untested, is in `tasks/completed.md`.

| # | Requirement | Where | Verified by |
|---|---|---|---|
| **T1** | **Document processing** | | |
| 1.1 | PDF text extraction; OCR for scanned PDFs | `processing/pdf.py`, `processing/ocr.py` | `tests/unit/test_pdf.py`, `test_ocr.py`; eval categories `digital_pdf`, `scanned_pdf` |
| 1.2 | Images: JPG, PNG, TIFF (multi-page) | `processing/image.py` | `test_ocr.py` (incl. multi-page TIFF), `test_detect.py`; eval `photo`, `tiff` |
| 1.3 | Spreadsheets: XLSX, XLS, CSV, multiple sheets | `processing/spreadsheet.py`, `extraction/spreadsheet_invoices.py` | `test_spreadsheet.py`; eval `xlsx`, `xls`, `csv` |
| 1.4 | Large PDFs (~1,000 pages) | batched OCR with live progress in `pdf.py`; `segment.py` | `test_pdf.py` (progress and batching); eval 1,000-page PDF |
| 1.5 | Corrupt, encrypted, empty and unsupported files fail cleanly | `processing/detect.py`, readers raise `ProcessingError` codes | `test_detect.py`, `test_dataset.py::test_corrupt_files_fail_with_expected_code`; eval `corrupt` |
| 1.6 | Noisy, rotated, low-quality scans | `ocr.py` preprocessing (denoise, deskew, adaptive threshold) | `test_ocr.py` (noise, rotation, noisy scanned PDF) |
| **T2** | **AI extraction** | | |
| 2.1 | Invoice number, date, supplier, customer, subtotal, tax, total, currency, line items as JSON | `extraction/schema.py`, `prompts.py`, providers | `test_extract.py`, `test_extraction_schema.py` |
| 2.2 | Configurable provider (Claude, OpenAI) | `extraction/providers/` | `test_extract.py` (stubbed SDK clients) |
| 2.3 | No invented values; null when absent | prompt rules + `extraction/grounding.py` | `test_extract.py` (grounding cases); eval hallucination rate |
| 2.4 | Confidence per field | `FieldValue.confidence`, `LOW_CONFIDENCE` rule | `test_validation.py`; UI confidence chips |
| 2.5 | Retry on invalid output | `extraction/extract.py` | `test_extract.py` (bad JSON, then success) |
| **T3** | **Validation** | | |
| 3.1 | Required fields, numeric checks, subtotal + tax = total, line sum, qty × price, dates, currency, negatives | `validation/rules.py` | `test_validation.py`; eval recall on seeded defects |
| 3.2 | Duplicates | `validation/duplicates.py` | `test_pipeline_service.py` (duplicate across documents); eval `DUPLICATE_INVOICE` recall |
| 3.3 | Flag for manual review | `needs_review`, review queue | `test_validation.py`, `test_invoices_api.py`, e2e |
| **T4** | **Backend API** | | |
| 4.1 | Upload single and multiple files | `POST /api/documents` | `test_documents_api.py`, e2e |
| 4.2 | Status and progress, extraction results, search, update after review | `api/routes/` | `test_documents_api.py`, `test_invoices_api.py`, `test_jobs_search_api.py` |
| 4.3 | Background processing, retries, reprocess failed jobs | arq worker `worker/tasks.py`, reprocess routes | `test_worker.py`, `test_jobs_search_api.py` |
| 4.4 | Authentication, rate limiting, input validation | `security.py` (`RequestGuard`: key, rate limit and size checked before the body is read) | `test_documents_api.py` (401, 429, 422), `test_request_guard.py` |
| **T5** | **Database and search** | | |
| 5.1 | Store metadata, results, validation, history, corrections | `db/models.py`, migration 0001 | `test_models.py`, API tests |
| 5.2 | Keyword and semantic search; filters | `search/service.py` (tsvector GIN, pgvector HNSW, RRF) | `test_search.py`, `test_jobs_search_api.py`, e2e |
| **T6** | **Frontend** | | |
| 6.1 | Upload, live progress, results, edit, review queue, search | `frontend/src` | Vitest (32 tests), Playwright e2e, browser walkthrough |
| **T7** | **Testing and evaluation** | | |
| 7.1 | Tests for processing, extraction, validation, API, failures | `backend/tests`, `frontend/tests`, `frontend/e2e` | `docs/test-results.md` |
| 7.2 | Accuracy, success and failure rates, processing time, with real metrics | `backend/eval/` | `docs/evaluation-report.md` |
| **Extra** | **Cross-verification PDF↔PDF and PDF↔Excel** | `reconciliation/matcher.py`, `/api/reconciliations`, Reconcile page | `test_reconciliation.py`, `test_reconciliation_api.py`, e2e |

## Deliverables

| Deliverable | Location | State |
|---|---|---|
| Git repository with README | `README.md` | Done; pushing to GitHub is left to the developer |
| Architecture diagram | `docs/architecture.md` | Done |
| Database schema | `docs/database-schema.md` | Done |
| Working API and UI | `backend/`, `frontend/` | Done; verified end to end |
| Processing pipelines | `backend/app/processing`, `extraction`, `validation` | Done |
| Tests and results | `docs/test-results.md` | Done |
| Evaluation report with real metrics | `docs/evaluation-report.md` | Rule-based baseline measured; the Claude run awaits an API key (`make eval-llm`) |
| Walkthrough video | `docs/media/walkthrough.mp4` (from `docs/walkthrough-script.md`) | Done: an automated recording of the running system with a synthesized voice, made by the agent |
| AI prompts and disclosure | `docs/ai-disclosure.md` | Done |
