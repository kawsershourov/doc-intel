# Spec 05 — Database and Search (Task 5)

## Acceptance criteria
- [ ] Tables: documents, document_pages, invoices, line_items, validation_issues, corrections, processing_events, reconciliation_runs, reconciliation_results.
- [ ] Every pipeline stage writes a processing event with status and duration.
- [ ] Keyword search uses a GIN-indexed tsvector; semantic search uses pgvector HNSW (cosine, 384-dim).
- [ ] Hybrid search merges both with reciprocal rank fusion (k=60).
- [ ] Filters: supplier, currency, date range, amount range, needs_review, status.
- [ ] SQL-injection-like queries are handled safely (parameterised).
