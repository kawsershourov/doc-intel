# Invoice desk: AI document intelligence for accounts payable

Finance teams receive invoices as digital PDFs, scans, phone photos, faxed TIFFs and spreadsheet exports, and today someone retypes them, checks the arithmetic and cross-checks the PDFs against the ledger by hand. This system does that work and sends a person only the invoices that need one:

1. **Read** every common format: PDF (text layer, with OCR for scanned pages, up to 2,000 pages), JPG, PNG, multi-page TIFF, XLSX, XLS and CSV.
2. **Extract** invoice number, date, supplier, customer, subtotal, tax, total, currency and line items as JSON, using Claude (default), OpenAI or an offline rule-based extractor. Every value carries a confidence and the exact text it came from; anything the source does not support is dropped rather than guessed.
3. **Validate**: missing fields, subtotal + tax ≠ total, line sum ≠ subtotal, quantity × price ≠ amount, bad or future dates, unknown currencies, duplicates and low confidence. Any error sends the invoice to the review queue.
4. **Store and search**: PostgreSQL with pgvector, keyword, semantic and hybrid search, with filters.
5. **Review**: a web console to upload, watch progress, compare the extraction with the original, correct values (audited), approve, search, and reconcile PDF↔PDF or PDF↔spreadsheet.

**[Walkthrough video (5½ min)](docs/media/walkthrough.mp4)** · [Architecture](docs/architecture.md) · [Database schema](docs/database-schema.md) · [Evaluation report](docs/evaluation-report.md) · [Test results](docs/test-results.md) · [AI disclosure](docs/ai-disclosure.md) · [Walkthrough script](docs/walkthrough-script.md) · [Requirements](docs/requirements.md) · [Roadmap](docs/roadmap.md)

## Results at a glance

<!-- results:start -->
Measured on the build machine (8-core, 8 GB laptop), with the offline rule-based provider. **No Claude run yet: there were no API credentials**; run `make eval-llm` to add one.

| | Result |
|---|---|
| Tests | 268 backend (94 % coverage) + 32 frontend + 1 end-to-end, all passing ([details](docs/test-results.md)) |
| Labelled evaluation set | 57 files (125 invoices) + one 1,000-page PDF (250 invoices) |
| Documents with the expected outcome (incl. 5 corrupt or encrypted files failing with the right code) | 100 % |
| Field accuracy: spreadsheets / classic layout / modern layout | 100 % / 96.5 % / 23.5 % (the modern layout is what the LLM is for) |
| Planted defects that reached review | 14 of 15 (the 15th, a missing customer, is flagged as a warning) |
| Invented values where the label is empty | 0 |
| 1,000-page PDF (950 text + 50 scanned pages) | 93 s, 10.8 pages/s, all 250 invoices split correctly |

Full figures, method and limitations: [docs/evaluation-report.md](docs/evaluation-report.md).
<!-- results:end -->

## Prerequisites (macOS, Homebrew)

```bash
brew install python@3.12 postgresql@18 pgvector redis tesseract node
brew services start postgresql@18
brew services start redis
```

Tesseract's English data ships with the formula. Node 20 or newer is needed for the frontend.

## Setup

```bash
make setup                          # backend venv + pip install, frontend npm install
cp backend/.env.example backend/.env
cp frontend/.env.local.example frontend/.env.local
make db                             # creates docintel, docintel_test, docintel_eval; enables pgvector; migrates
```

Then run the three processes, one per terminal:

```bash
make api      # FastAPI on http://localhost:8000  (OpenAPI docs: http://localhost:8000/docs)
make worker   # arq worker: OCR, extraction, validation, indexing
make web      # Next.js on http://localhost:3000
```

A `docker-compose.yml` with Dockerfiles is included for reviewers who prefer containers. **It is untested**: the build machine had no Docker, and everything was verified with the native setup above.

## Configuration (`backend/.env`)

| Key | Default | Meaning |
|---|---|---|
| `API_KEY` | `dev-local-key` | Required in the `X-API-Key` header on every `/api` route except `/api/health` |
| `LLM_PROVIDER` | `anthropic` | `anthropic`, `openai` or `heuristic` (offline, rule-based) |
| `LLM_MODEL` | `claude-opus-5-5` for Anthropic | Any model id from that provider; `claude-sonnet-5-5` costs less |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | – | Credentials for the chosen provider |
| `OPENAI_BASE_URL` | – | Optional OpenAI-compatible gateway for `LLM_PROVIDER=openai` (for example OpenRouter or OpenCode, to run DeepSeek and other models) |
| `LLM_CONCURRENCY` | `4` | Parallel extraction calls per document |
| `EMBEDDING_BACKEND` | `fastembed` | Local `bge-small-en-v1.5`; `hash` is for tests only |
| `DATABASE_URL`, `REDIS_URL` | localhost | Connection strings |
| `STORAGE_DIR` | `backend/storage` | Where uploads are kept, under random names |
| `MAX_UPLOAD_MB`, `MAX_REQUEST_MB`, `MAX_PDF_PAGES` | `200`, `1000`, `2000` | Per-file, per-request and page limits |
| `OCR_DPI`, `OCR_WORKERS` | `300`, CPU count (max 8) | OCR quality against speed |
| `LOW_CONFIDENCE` | `0.7` | Below this a field is flagged for review |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed browser origins |

The frontend reads `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_API_KEY` from `frontend/.env.local`.

### Switching the AI provider

Set `LLM_PROVIDER` (and the matching key) in `backend/.env`, then restart the worker. Existing documents keep their results until you click **Reprocess** or call `POST /api/documents/{id}/reprocess`. Reprocessing replaces a document's invoices, so it is refused with 409 when a reviewer has corrected any of them; add `?force=true` to discard those corrections deliberately. With `heuristic` the whole system runs offline, which is useful for demos and CI, but its accuracy on unfamiliar layouts is much lower (see the evaluation).

## Using the API

Interactive documentation is at `/docs`. The main routes, all under `/api`:

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/documents` | Upload one or more files (multipart `files`); returns `202` with document ids and any rejected files |
| `GET` | `/documents` | List with status, progress and invoice counts; filters `status`, `needs_review`, `q` |
| `GET` | `/documents/{id}` | Status, progress, warnings and the processing history |
| `GET` | `/documents/{id}/results` | Extracted invoices with fields, confidence, evidence, line items and issues |
| `GET` | `/documents/{id}/pages`, `/documents/{id}/file` | Page text; the original file |
| `POST` | `/documents/{id}/reprocess`, `/jobs/reprocess-failed` | Queue one document, or every failed one, again (409 if it has corrections, unless `force=true`) |
| `GET` | `/invoices` | Invoices, filterable by review state (the review queue) |
| `GET`, `PATCH` | `/invoices/{id}` | Read; correct fields or line items and optionally approve (audited, re-validated) |
| `GET` | `/invoices/{id}/corrections` | The correction history |
| `GET` | `/search?q=&mode=keyword\|semantic\|hybrid` | Search, with filters for supplier, dates, amounts, currency and review state |
| `POST`, `GET` | `/reconciliations`, `/reconciliations/{id}` | Cross-check two groups of documents |
| `GET` | `/metrics`, `/health` | Throughput and status counts; liveness of the database and Redis |

```bash
curl -H "X-API-Key: dev-local-key" -F "files=@invoice.pdf" -F "files=@ledger.xlsx" http://localhost:8000/api/documents
```

## Tests and evaluation

```bash
make test       # backend pytest with coverage, frontend Vitest
make e2e        # Playwright: upload → review → correct → search → reconcile, against the real stack
make lint       # ruff
make eval       # regenerate the labelled dataset, run the offline baseline, write docs/evaluation-report.md
make eval-llm   # the same with Claude (needs ANTHROPIC_API_KEY; PROVIDER=openai for OpenAI)
```

Backend tests need the local Postgres and use the `docintel_test` database; they never call an LLM. The latest real output is in [docs/test-results.md](docs/test-results.md).

## Design decisions

- **FastAPI and Python throughout.** PDF parsing, OCR, spreadsheets, embeddings and both LLM SDKs are Python libraries, so the API and the worker share one codebase, one data model and one test suite.
- **A queue between API and processing (arq + Redis).** Uploads return at once, a crash while parsing a hostile file cannot take the API down, failed jobs retry with backoff, and throughput scales by starting more workers.
- **pgvector instead of a separate vector database.** One vector per invoice is a small corpus, and search needs SQL filters anyway. Keeping the vectors in Postgres means one store to back up and secure, and nothing to keep in sync. HNSW handles millions of rows.
- **Grounding as the anti-hallucination guard.** The model must quote the text each value came from, and a value whose quote or number is not in the source is set to null and flagged. Validation then catches documents whose own arithmetic is wrong, so a person sees both kinds of problem.
- **Deterministic paths where possible.** Spreadsheets are mapped column by column without an LLM, which is exact and free. Segmentation of multi-invoice PDFs is rule-based and testable.
- **A rule-based provider behind the same interface,** used as the offline baseline in the evaluation and as the test double, so the suite never needs the network.

## Security

- Every API route except health requires `X-API-Key`. Every `/api` route is limited to 300 requests per minute per client, and uploads to 30. The key, the rate limit and the request size (`MAX_REQUEST_MB`) are checked before the request body is read, so an anonymous or oversized upload is refused without being written to disk.
- File types come from magic bytes, never the extension. Spoofed, empty, encrypted and damaged files are rejected or fail with a stable error code.
- Pillow's decompression-bomb limit is on, spreadsheets are opened read-only, and macros are never executed. There are page and size caps.
- Uploads are stored under random names outside any served folder, and error messages are scrubbed of server paths.
- All SQL goes through SQLAlchemy with bound parameters. CORS is an allowlist. Secrets live only in `backend/.env`, which is git-ignored.
- The text sent to the LLM is framed as data, and the prompt tells the model to ignore instructions inside documents. Grounding limits what a manipulated answer can inject.
- **Demo limitation:** the browser holds the API key (`NEXT_PUBLIC_API_KEY`). That is acceptable on a local machine only. In production, put the API behind a server-side proxy or session authentication, and issue one key per integration.

## Scaling

- **Workers:** run more workers (processes or machines) against the same Redis. Each OCRs pages in parallel through a process pool.
- **Large PDFs:** pages are handled in batches of 16 with progress saved after each, so memory stays flat. The 1,000-page benchmark is in the evaluation report. Spreading one huge PDF over several workers is on the roadmap.
- **Storage:** move to S3 or GCS by replacing the two call sites that write and read `STORAGE_DIR`.
- **Database:** indexed for every filter. Beyond a single machine, add read replicas for search and partition invoices by month.

## Known limitations

- **No live LLM run on the build machine.** No Claude or OpenAI credentials were available, so the LLM providers are verified with stubbed SDK clients, and the measured evaluation covers the rule-based baseline only. Run `make eval-llm` once a key is set; the report then shows both side by side.
- **Synthetic evaluation data.** The labelled dataset is generated (seeded, reproducible), English only, with three invoice layouts. Real-world accuracy needs a sample of real documents.
- **Duplicates depend on processing order.** The second copy of an invoice is flagged, not the first. When two copies are processed at the same moment by different workers, neither may see the other.
- **Validation tolerance is relative.** Totals are compared within max(0.01, 0.5 % of the total), which may hide real differences on very large invoices. It is a one-line change in `validation/rules.py`.
- **OCR is English-only Tesseract.** Handwriting and very poor photos are not reliable; such pages get low confidence and go to review.
- **No inline TIFF preview** in the browser (browsers can't display TIFF). The page text is shown instead.

## Project layout

```
backend/   FastAPI app (app/), arq worker, Alembic migrations, tests/, eval/ (dataset generator + runner)
frontend/  Next.js App Router console, Vitest unit tests, Playwright e2e
docs/      architecture, schema, evaluation report, test results, AI disclosure, walkthrough script
specs/     one spec per feature with measurable acceptance criteria
tasks/     todo, progress (with blockers) and completed (what was verified and how)
```

Development followed the workflow in `AGENTS.md`: spec, failing test, implementation, full suite, browser check, then a record of what passed, what failed and what is untested.
