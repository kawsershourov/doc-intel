# Database schema

PostgreSQL 18 with the `vector` extension (pgvector). One migration (`backend/alembic/versions/0001_initial.py`) creates everything below. Money is `NUMERIC(18,2)`, never float. All primary keys are UUIDs. Child rows are deleted with their parent (`ON DELETE CASCADE`), except reconciliation findings, which keep their text when an invoice is reprocessed (`SET NULL`).

```mermaid
erDiagram
    documents ||--o{ document_pages : "has"
    documents ||--o{ invoices : "contains"
    documents ||--o{ processing_events : "logs"
    invoices ||--o{ line_items : "has"
    invoices ||--o{ validation_issues : "raises"
    invoices ||--o{ corrections : "audited by"
    reconciliation_runs ||--o{ reconciliation_results : "produces"
    invoices |o--o{ reconciliation_results : "left / right"

    documents {
        uuid id PK
        varchar filename
        text stored_path "UUID name under STORAGE_DIR"
        varchar sha256 "indexed; exact-file duplicates"
        varchar file_type "pdf jpeg png tiff xlsx xls csv"
        bigint size_bytes
        varchar status "queued processing completed failed; indexed"
        varchar error_code "CORRUPT_FILE ENCRYPTED_PDF ..."
        text error_message "server paths scrubbed"
        int page_count
        int processed_pages "live progress"
        int attempts
        jsonb warnings
        timestamptz created_at
        timestamptz updated_at
        timestamptz completed_at
    }
    document_pages {
        uuid id PK
        uuid document_id FK
        int page_no "unique with document_id"
        text text
        varchar method "text or ocr"
        float ocr_confidence
    }
    invoices {
        uuid id PK
        uuid document_id FK
        int page_start
        int page_end
        varchar source "anthropic openai heuristic spreadsheet"
        varchar invoice_number
        varchar invoice_number_norm "for duplicates and matching"
        date invoice_date
        varchar supplier_name
        varchar supplier_norm
        varchar customer_name
        numeric subtotal
        numeric tax
        numeric total
        varchar currency "ISO 4217"
        jsonb fields "value, confidence, evidence per field"
        bool needs_review
        varchar review_status "pending approved corrected"
        text search_text
        tsvector search_tsv "generated from search_text"
        vector embedding "384 dims, bge-small-en-v1.5"
        timestamptz created_at
        timestamptz updated_at
    }
    line_items {
        uuid id PK
        uuid invoice_id FK
        int position
        text description
        numeric quantity "18,4"
        numeric unit_price
        numeric amount
    }
    validation_issues {
        uuid id PK
        uuid invoice_id FK
        varchar code "TOTAL_MISMATCH MISSING_FIELD ..."
        varchar severity "error or warning"
        varchar field
        text message
    }
    corrections {
        uuid id PK
        uuid invoice_id FK
        varchar field
        jsonb old_value
        jsonb new_value
        varchar corrected_by
        timestamptz created_at
    }
    processing_events {
        uuid id PK
        uuid document_id FK
        varchar stage "detect extract_text segment extract_fields validate index"
        varchar status "succeeded failed"
        text message
        int duration_ms
        timestamptz created_at
    }
    reconciliation_runs {
        uuid id PK
        uuid_array left_document_ids
        uuid_array right_document_ids
        jsonb summary "count per finding kind"
        timestamptz created_at
    }
    reconciliation_results {
        uuid id PK
        uuid run_id FK
        varchar kind "matched field_mismatch missing_left ..."
        varchar invoice_number
        uuid left_invoice_id FK
        uuid right_invoice_id FK
        varchar field
        text left_value
        text right_value
    }
```

## Indexes

| Index | Table (columns) | Type | Serves |
|---|---|---|---|
| `ix_invoices_search_tsv` | invoices (`search_tsv`) | GIN | keyword search (`websearch_to_tsquery`, `ts_rank_cd`) |
| `ix_invoices_embedding_hnsw` | invoices (`embedding vector_cosine_ops`), m=16, ef_construction=64 | HNSW | semantic search (cosine distance) |
| `ix_invoices_number_supplier` | invoices (`invoice_number_norm`, `supplier_norm`) | B-tree | duplicate detection, reconciliation |
| single-column | invoices (`document_id`, `invoice_date`, `supplier_norm`, `total`, `currency`, `needs_review`) | B-tree | list and search filters, review queue |
| single-column | documents (`sha256`, `status`) | B-tree | same-file duplicates, status filters, reprocess-failed |
| single-column | line_items, validation_issues, corrections (`invoice_id`); validation_issues (`code`); processing_events (`document_id`); reconciliation_results (`run_id`) | B-tree | child lookups |
| `uq_document_pages_doc_page` | document_pages (`document_id`, `page_no`) | unique | one row per page; idempotent reprocess |

## Notes

- **Why one database:** pgvector keeps the embeddings next to the rows they describe. Hybrid search runs the keyword and the vector query against the same rows and fuses the two rankings with reciprocal rank fusion (k = 60). There is no second store to keep in sync, back up or secure.
- **Search text:** `search_text` is built from the invoice fields, the line descriptions and the first part of the source page. `search_tsv` is a generated column using the `simple` configuration, so invoice numbers and supplier names are not stemmed away.
- **Typed columns and JSONB:** the typed columns hold the values that filters, duplicates and reconciliation use. `fields` (JSONB) keeps the per-field confidence and evidence quote shown in the UI.
- **Idempotent reprocessing:** a run deletes the document's pages and invoices (cascading to lines and issues) and writes them again. `processing_events` is kept, so the history shows every attempt.
- **Corrections:** a correction is never an overwrite. It writes a `corrections` row with the old and new values, then revalidates and re-embeds the invoice.
