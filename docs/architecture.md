# Architecture

## Components

```mermaid
flowchart LR
    user([Reviewer in a browser])
    subgraph web["Next.js 16 (frontend/)"]
        ui["Documents · Review · Search · Reconcile"]
    end
    subgraph api["FastAPI (backend/app/api)"]
        routes["REST routes, /docs (OpenAPI)<br/>X-API-Key, rate limits, CORS allowlist"]
        svc["services: uploads, corrections,<br/>search, reconciliation"]
    end
    redis[("Redis<br/>arq job queue")]
    subgraph worker["arq worker (backend/app/worker)"]
        pipe["pipeline: detect → extract text → segment<br/>→ extract fields → validate → index"]
        ocr["OCR process pool<br/>(Tesseract + OpenCV)"]
        emb["fastembed<br/>bge-small-en-v1.5 (local)"]
    end
    llm{{"LLM provider<br/>Anthropic (default) · OpenAI · heuristic"}}
    store[("File storage<br/>STORAGE_DIR, UUID names")]
    pg[("PostgreSQL 18 + pgvector<br/>tsvector GIN · HNSW")]

    user --> ui
    ui -- "fetch / XHR upload" --> routes
    routes --> svc
    svc -- "write upload" --> store
    svc -- "rows, search, review" --> pg
    svc -- "enqueue job id" --> redis
    redis -- "process_document" --> pipe
    pipe --> ocr
    pipe -- "invoice text" --> llm
    pipe --> emb
    pipe -- "read file" --> store
    pipe -- "pages, invoices, issues, events, progress" --> pg
```

- **API** (`uvicorn app.main:app`): async FastAPI. Uploads are streamed to disk in 1 MB chunks and their type is checked from magic bytes; each accepted file gets a `documents` row and a queued job, and the response is `202 Accepted`. All other heavy work happens in the worker.
- **Worker** (`arq app.worker.tasks.WorkerSettings`): runs up to 4 jobs at once, with a 1-hour job timeout. An unexpected error is retried up to 3 tries with a 5 s × try backoff. A `ProcessingError` such as a corrupt file is final and is recorded on the document. Workers are stateless, so scaling out means starting more of them against the same Redis and Postgres.
- **Postgres + pgvector**: the single store for documents, page text, invoices, issues, the correction audit and reconciliation runs. Keyword search uses a generated `tsvector` and a GIN index; semantic search uses a 384-dimension `vector` and an HNSW index (see [database-schema.md](database-schema.md)).
- **LLM providers** (`app/extraction/providers`): a small `LLMProvider` protocol with three implementations. `anthropic` (default model `claude-opus-5-5`, structured output against a JSON schema) and `openai` call the hosted models. `heuristic` is a rule-based extractor used as the offline baseline and as the test double. `LLM_PROVIDER` selects one.
- **Frontend**: Next.js App Router with TanStack Query. The document list polls every 2 s while anything is queued or processing; the detail page shows the original file next to the editable extraction.

## One document, end to end

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as API
    participant FS as File storage
    participant DB as Postgres
    participant Q as Redis (arq)
    participant W as Worker
    participant L as LLM provider

    B->>A: POST /api/documents (multipart, X-API-Key)
    A->>FS: stream to <uuid>.<ext>, sha256, size cap
    A->>A: detect type from magic bytes (reject spoofed / empty / unsupported → 422)
    A->>DB: insert documents(status=queued)
    A->>Q: enqueue process_document(id)
    A-->>B: 202 {documents:[{id, status:queued}], rejected:[...]}
    loop every 2 s while queued/processing
        B->>A: GET /api/documents
        A->>DB: status, processed_pages / page_count
    end
    Q->>W: process_document(id)
    W->>DB: status=processing, attempts+1, clear old pages/invoices
    W->>FS: read file
    W->>W: text layer per page, OCR for pages with fewer than 30 characters (batches of 16, process pool)
    W->>DB: processed_pages after each batch (live progress)
    W->>W: segment pages into invoices (header + invoice number)
    par up to LLM_CONCURRENCY segments
        W->>L: page text → JSON {value, confidence, evidence} per field
        L-->>W: extraction
    end
    W->>W: grounding: values whose evidence is not in the text → null + UNGROUNDED_VALUE
    W->>W: validation rules + duplicate lookup → issues, needs_review
    W->>W: embed search text (fastembed)
    W->>DB: invoices, line_items, validation_issues, embedding, status=completed
    B->>A: GET /api/documents/{id}/results
    B->>A: PATCH /api/invoices/{id} (correction)
    A->>DB: corrections audit row, revalidate, re-embed
```

Every stage writes a `processing_events` row with its duration. A failure records the stage, the error code and a message with server paths removed, then sets `status=failed`. `POST /api/documents/{id}/reprocess` and `POST /api/jobs/reprocess-failed` queue the job again; reprocessing replaces the extracted rows and keeps the event history, and it is refused while reviewers' corrections exist unless `force=true`. A job cancelled at the worker's time limit is recorded as `WORKER_INTERRUPTED`. A document left `processing` by a crashed worker (older than the job time limit) is marked `WORKER_LOST` at worker startup, every 10 minutes, and on any reprocess call, so it can always be retried.

## Pipeline stages

| Stage | Module | What it does | Failure codes |
|---|---|---|---|
| detect | `processing/detect.py` | Magic-byte sniffing (`%PDF`, JPEG, PNG, TIFF, ZIP→XLSX, OLE→XLS, text→CSV); the extension is never trusted | `EMPTY_FILE`, `UNSUPPORTED_TYPE`, `CORRUPT_FILE` |
| extract_text | `processing/pdf.py`, `image.py`, `ocr.py`, `spreadsheet.py` | PDF text layer with OCR fallback per page; images and every TIFF frame through OCR (grayscale, upscale, denoise, deskew, adaptive threshold); every sheet of XLSX/XLS/CSV with encoding and delimiter sniffing. A bad page becomes a warning, not a failure | `CORRUPT_FILE`, `ENCRYPTED_PDF`, `TOO_MANY_PAGES`, `OCR_FAILED` (`TOO_LARGE` is rejected at upload) |
| segment | `processing/segment.py` | Splits a PDF into invoices: a page with an invoice header and a new number starts an invoice, pages without one continue it. Spreadsheets are mapped column by column (synonym list) instead: one row per invoice, or line rows grouped by invoice number | – |
| extract_fields | `extraction/` | The provider returns the 8 fields plus line items, each with confidence and an evidence quote; invalid JSON is retried; grounding drops anything not supported by the source text | `EXTRACTION_FAILED` (per invoice: timeouts, provider errors, JSON still invalid after retries; the document fails only if every invoice fails) |
| validate | `validation/rules.py`, `duplicates.py` | Required fields; subtotal + tax = total; Σ lines = subtotal; qty × price = amount; dates; ISO-4217; negatives; low confidence; duplicate number + supplier | issues only |
| index | `search/` | Builds the search text and embeds it | – |

## Why these choices

- **FastAPI, Python end to end:** OCR, PDF, spreadsheets, embeddings and the LLM SDKs are all Python, so the API and the worker share one codebase and one test suite. Async FastAPI keeps the API responsive while the worker does the CPU work.
- **Postgres + pgvector, no separate vector database:** the corpus is small (one vector per invoice), filters need SQL anyway, and a single store removes a whole class of consistency problems. HNSW handles millions of rows before a dedicated engine would pay off.
- **A queue, not background threads:** uploads return immediately, a crashing parser cannot take the API down, and adding throughput means adding worker processes.
- **Grounding before trust:** the model must quote its evidence; values the source text does not support are dropped and flagged. Amounts must appear as a number in the text, dates as a date in the text (either reading of 05/03), and invoice numbers exactly (ignoring only spacing and case); only names are matched fuzzily. That is the main defence against invented numbers, and validation then catches arithmetic the document itself gets wrong.
- **Local embeddings:** semantic search works offline and costs nothing per query; switching to a hosted embedding model is a change to one class.

## Scaling notes

- **Throughput:** run N worker processes, or N machines, against the same Redis. OCR already uses a process pool inside each worker, so size `OCR_WORKERS` × workers to the number of cores.
- **Big PDFs:** pages are read and OCR'd in batches of 16 with progress written after each batch, so memory stays flat. The 1,000-page PDF is measured in the [evaluation report](evaluation-report.md). Splitting one huge PDF across several workers is a roadmap item.
- **Storage:** `STORAGE_DIR` is a local folder behind one module (`services/documents.py` writes, the pipeline reads). Moving to S3 or GCS means changing those two call sites to object keys and presigned reads.
- **Database:** the read paths are indexed (see the schema). Beyond one machine, add read replicas for search and partition `invoices` by month.
