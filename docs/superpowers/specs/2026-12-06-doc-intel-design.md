# Plan: AI-Powered Document Intelligence System (Interview Task 1.3)

## Context
The user has a 5-day AI Engineer interview assignment (`Ai Engineer Task 1.3.pdf`). A company gets thousands of financial documents a day: invoices, receipts, scanned PDFs (around 1,000 pages), images, XLSX/XLS and CSV files. Staff currently extract invoice data by hand, check the math, and cross-check PDF↔PDF and PDF↔Excel. The task is to automate this end to end, from processing through extraction, validation, storage and search to the API, the UI, tests and evaluation. It also needs 9 deliverables: repo, README, architecture and schema docs, a working app, processing pipelines, tests and results, an evaluation report with real metrics, a walkthrough video, and an AI-use disclosure.

The work must follow the user's `Agentic_Development.txt`:
- a spec with measurable acceptance criteria for each feature;
- a failing test first, then the implementation, then the full test suite;
- a browser check;
- a record of what passed, what failed and what is untested;
- the project layout `AGENTS.md`, `docs/`, `specs/`, `tasks/{todo,progress,completed}.md`.

**The user decided:**
- **Backend:** FastAPI (Python).
- **Infrastructure:** Homebrew-native Postgres + pgvector + Redis, plus an untested docker-compose file for reviewers.
- **AI provider:** configurable between Claude and OpenAI.
- **Cross-verification:** build PDF↔PDF and PDF↔Excel reconciliation.

**Environment found:**
- **Hardware:** macOS with 8 GB RAM and 8 cores.
- **Installed:** Homebrew, Node 26, Python 3.14, Tesseract 5.5 (English only), git. `ANTHROPIC_API_KEY` and `ANTHROPIC_BASE_URL` are set.
- **Not installed:** Docker, Postgres, Redis, poppler.
- **Starting point:** no code exists yet. This is a greenfield repo.

## Approach (chosen)
- **Python backend:** a FastAPI API plus an **arq** worker on Redis. OCR, pandas and the AI calls are all native Python, so there is one language for every heavy stage.
- **Frontend:** Next.js (App Router, TypeScript, Tailwind, TanStack Query).
- **Database:** PostgreSQL 17 + **pgvector**. Postgres stores the data and does keyword search (tsvector); pgvector stores the embeddings for semantic search, so no separate vector database is needed.
- **Embeddings:** a local **fastembed** model (bge-small-en-v1.5, 384 dimensions, ONNX), so semantic search needs no extra API key.
- **Python version:** 3.12, installed with brew, because the ML wheels (onnxruntime, fastembed) lag behind 3.14.

**Rejected:** NestJS API + Python worker means two backends and twice the test surface in 5 days. Docker Desktop is too heavy for 8 GB of RAM.

## Repo layout: `/Users/kawsershourov/Desktop/Ai Engineer/doc-intel/` (git init)
```
AGENTS.md  README.md  docker-compose.yml  Makefile  .env.example
docs/   architecture.md (mermaid diagram) · database-schema.md (ERD) · requirements.md · roadmap.md
        evaluation-report.md · test-results.md · ai-disclosure.md (prompts used) · walkthrough-script.md
        superpowers/specs/2026-12-06-doc-intel-design.md (this design)
specs/  01-document-processing … 07-testing-evaluation, 08-cross-verification (acceptance criteria each)
tasks/  todo.md · progress.md · completed.md (verification results per task)
backend/app/
  config.py, security.py (API key, rate limit), main.py
  db/        models.py, session.py, alembic/ migrations
  processing/ detect.py (magic-byte sniffing), pdf.py (PyMuPDF), ocr.py (Tesseract + OpenCV preprocessing),
             spreadsheet.py (pandas + openpyxl/xlrd), segment.py (split multi-invoice PDFs), pipeline.py
  extraction/ schema.py (Pydantic), prompts.py, providers/{base,anthropic,openai,heuristic}.py, grounding.py
  validation/ rules.py, duplicates.py
  search/     embeddings.py, keyword.py, semantic.py (hybrid with RRF)
  reconciliation/ matcher.py
  worker/     tasks.py (arq), progress events
  api/routes/ documents.py, invoices.py, search.py, reconciliation.py, jobs.py, health.py
backend/tests/ unit/ · api/ · fixtures/
backend/eval/  generate_dataset.py, run_eval.py, dataset/ (generated, labelled ground truth JSON)
frontend/      Next.js app + Vitest + one Playwright end-to-end test
```

## Design by task
**T1 Processing.**
- **File type:** detected from magic bytes, not the extension; spoofed or unsupported files are rejected.
- **PDF:** PyMuPDF reads each page. If a page has less than about 30 characters of text, it is rendered at 300 DPI and OCR'd.
- **OCR:** runs in a process pool to use all 8 cores. Before OCR, images are converted to grayscale, deskewed, denoised and binarized with adaptive thresholding. Tesseract's per-word confidence is stored.
- **Images:** JPG, PNG and multi-page TIFF are read with Pillow.
- **Spreadsheets:** every sheet is read. Column headers are matched to invoice fields through a synonym list, with an optional AI fallback. Two shapes are recognized: a register (one row per invoice) and a line-item sheet (rows grouped by invoice number).
- **Large PDFs:** progress is tracked per page, so a 1,000-page PDF is streamed rather than loaded whole. A segmenter splits a PDF into invoices using page boundaries and invoice-header patterns.
- **Corrupt or locked files:** corrupt, encrypted or empty files fail with a clear error code and never crash the worker.

**T2 Extraction.**
- **Providers:** `LLMProvider` has three implementations. Anthropic (default) and OpenAI are chosen by `LLM_PROVIDER`. A rule-based heuristic provider serves as the offline baseline and test double.
- **Output:** structured JSON validated by Pydantic: invoice_number, invoice_date, supplier_name, customer_name, subtotal, tax, total, currency, and line_items (description, qty, unit_price, amount).
- **Per field:** each field carries a `value`, a `confidence` from 0 to 1, and an `evidence` quote.
- **No invented values:** the prompt requires null when a field is absent, and grounding.py nulls or flags any value whose evidence isn't found in the source text.
- **Failures:** invalid JSON is retried with backoff.

**T3 Validation.** Each rule produces a code, a severity, a field and a message:
- a required field is missing;
- a number is non-numeric or negative;
- subtotal + tax ≠ total (tolerance max(0.01, 0.5%));
- the sum of line amounts ≠ subtotal;
- qty × unit_price ≠ amount;
- the date can't be parsed or is in the future;
- the currency isn't an ISO-4217 code;
- duplicates: the same supplier + invoice number, or the same file hash;
- low confidence (below 0.7).

Any error, or any low confidence, sets `needs_review = true`.

**T4 API** (FastAPI, OpenAPI docs, `X-API-Key` header, rate limited):
| Method and path | Purpose |
|---|---|
| `POST /api/documents` | Multi-file upload; returns 202 with the job IDs |
| `GET /api/documents` | List documents (filters: status, review, supplier, date, amount, q) |
| `GET /api/documents/{id}` | Status, progress and processing history |
| `GET /api/documents/{id}/results` | The extracted invoices for a document |
| `GET /api/invoices/{id}` | One invoice |
| `PATCH /api/invoices/{id}` | Manual correction; logged, then revalidated and re-embedded |
| `POST /api/documents/{id}/reprocess` | Reprocess one document |
| `POST /api/jobs/reprocess-failed` | Reprocess all failed jobs |
| `GET /api/search?q=&mode=keyword\|semantic\|hybrid` | Search |
| `POST/GET /api/reconciliations` | Run and read cross-verification |
| `GET /api/health` | Health check |
| `GET /api/metrics` | Metrics |

The arq worker does the OCR and AI calls, retries with backoff, and sends jobs that keep failing to `failed`.

**T5 Database tables:**
- `documents`: metadata, sha256, status, page_count, error.
- `document_pages`: text, method (text or OCR), OCR confidence.
- `invoices`: typed columns plus JSONB fields and confidence, needs_review, a `tsvector` for keyword search and a `vector(384)` embedding.
- `line_items`.
- `validation_issues`.
- `corrections`: an audit trail of manual edits.
- `processing_events`: stage, status, duration_ms.
- `reconciliation_runs` and `reconciliation_results`.

Search uses GIN and HNSW indexes. Hybrid search combines keyword and semantic results with reciprocal rank fusion.

**T6 Frontend.**
- **Upload:** a dropzone for multiple files, and a document table with live progress (polled every 2 seconds).
- **Document detail:** the page text or preview next to the extracted fields, which can be edited inline, along with validation issues and history.
- **Review queue:** invoices flagged for manual review.
- **Search:** keyword, semantic and hybrid modes.
- **Reconciliation:** pick documents and see a mismatch table.

I'll use the frontend-design skill when building it.

**Cross-verification.** Invoices from the chosen documents are matched by normalized invoice number + supplier, with fuzzy matching as a fallback. The report covers mismatches in total, tax, date and line items, invoices missing on either side, and duplicates. It is available in the API and the UI.

**Security and performance:**
- **Upload limits:** size and page caps.
- **Malicious files:** `PIL.MAX_IMAGE_PIXELS` guards against decompression bombs; spreadsheets are read in read-only mode and macros are never run.
- **Storage:** files are saved under UUID names outside any public folder.
- **Database safety:** SQLAlchemy uses parameterized queries.
- **Access:** CORS is limited to an allowlist, and secrets live only in `.env`.
- **Speed and scaling:** the API stays async, OCR runs in parallel, and you scale by adding workers.

## T7 Testing & evaluation
- **pytest** with mocked AI providers:
  - processing: PDF text, OCR on noisy images, multi-page TIFF, multi-sheet XLSX, XLS and CSV;
  - extraction: parsing, grounding, null handling;
  - every validation rule;
  - reconciliation;
  - API endpoints against a test Postgres database;
  - failure cases: corrupt, encrypted and empty files, spoofed extensions, AI timeouts and bad JSON, and the reprocess flow.
- **Frontend:** Vitest for components, plus one Playwright upload-to-review end-to-end test.
- **Coverage:** reported in `docs/test-results.md`.
- **Labelled dataset:** `eval/generate_dataset.py` will make about 60 synthetic documents with ground-truth JSON: digital PDFs in several templates; scanned PDFs (rasterized, then noise, blur and rotation); JPG and PNG photos; multi-page TIFF; XLSX, XLS and CSV; deliberately corrupt files; seeded math errors and duplicates; and one 1,000-page PDF.
- **Evaluation run:** `eval/run_eval.py` measures accuracy per field and overall, line-item F1, success and failure rates, recall of the validation rules on the seeded errors, and processing time (p50/p95 per document and per page, plus throughput on the 1,000-page PDF).
- **Providers compared:** Claude and the heuristic baseline (OpenAI too if a key is provided).
- **Honesty:** the synthetic data's limits are stated in `docs/evaluation-report.md`.

## Execution order (one git commit per milestone; `tasks/` updated after each)
1. **M0:** brew install python@3.12, postgresql@17, pgvector and redis; scaffold the repo, AGENTS.md, specs and tasks; set up alembic.
2. **M1:** T1 processing.
3. **M2:** T2 extraction (check the claude-api skill for current model IDs; the default model is set in config).
4. **M3:** T3 validation.
5. **M4:** T5 database and search.
6. **M5:** T4 API and worker.
7. **M6:** cross-verification.
8. **M7:** T6 frontend.
9. **M8:** dataset, evaluation run and report.
10. **M9:** README, architecture and schema docs, AI disclosure, walkthrough script, final full test run.

## Verification
- **Tests:** `make test` (backend pytest + coverage, frontend vitest) passes, with the output saved to `docs/test-results.md`.
- **Evaluation:** `make eval` produces `docs/evaluation-report.md` with real measured numbers.
- **Live run:** start the API, the worker and the Next.js app, then use Claude in Chrome to upload a mix of files, watch progress, correct a field, run search and reconciliation, and reprocess a failed job.
- **Untested:** the docker-compose file isn't run locally (no Docker), and this is recorded as untested.
- **Left for the user:** recording the video (from the script I provide), and the GitHub push, which needs their go-ahead.
