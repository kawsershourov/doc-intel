# Spec 04 — Backend API (Task 4)

## Acceptance criteria
- [ ] `POST /api/documents` accepts up to 50 files, returns 202 with accepted + rejected lists, and enqueues background jobs.
- [ ] `GET /api/documents/{id}` returns status, progress (processed_pages/page_count) and processing history.
- [ ] `GET /api/documents/{id}/results` returns invoices with fields, line items and validation issues.
- [ ] `GET /api/search` supports keyword, semantic and hybrid modes plus filters.
- [ ] `PATCH /api/invoices/{id}` applies manual corrections, logs an audit record per field, re-validates and re-indexes.
- [ ] `POST /api/documents/{id}/reprocess` and `POST /api/jobs/reprocess-failed` requeue failed work; reprocessing a running document → 409.
- [ ] All endpoints except `/api/health` require `X-API-Key`; uploads are rate limited.
- [ ] OCR and AI run in a background worker (arq/Redis) with retries.
