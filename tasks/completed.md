# Completed

| Task | Verification | Result | Untested |
|---|---|---|---|
| T1 Scaffold, infra, config | `pytest tests/unit/test_config.py`; `psql` shows pgvector 0.8.7 on PG 18.7; `redis-cli -h localhost ping` → PONG | 2/2 pass | — |
| T2 File type detection | `pytest tests/unit/test_detect.py` | 12/12 pass | — |
| T3 OCR + images | `pytest tests/unit/test_ocr.py` (noisy 0.15 + 4° rotation, JPEG q30, 3-frame TIFF) | 7/7 pass | Non-English OCR (only `eng` traineddata installed) |
| T4 PDF extraction | `pytest tests/unit/test_pdf.py` (digital, scanned, mixed, encrypted, corrupt, truncated, page cap, progress) | 8/8 pass | — |
| T5 Spreadsheets | `pytest tests/unit/test_spreadsheet.py` (multi-sheet, title rows, XLS, `;`+cp1252 CSV) | 10/10 pass | Merged cells, formulas without cached values |
| T6 Segmentation + dispatch | `pytest tests/unit/test_segment.py` | 10/10 pass | — |
| T7 Schema, money/date parsing, heuristic | `pytest tests/unit/test_extraction_schema.py` | 29/29 pass | — |
| T8 LLM providers + grounding | `pytest tests/unit/test_extract.py` (stubbed SDK clients) | 20/20 pass | **Live Claude/OpenAI call — no credentials on this machine** |
| T9 Validation rules (spec 03) | `pytest tests/unit/test_validation.py` | 13/13 pass | — |
| T10 DB schema | `pytest tests/unit/test_models.py`; `alembic upgrade head` on dev DB | 3/3 pass | — |
| T11 Search (spec 05) | `pytest tests/unit/test_search.py`; `pytest -m slow` (real bge-small) | 9/9 + 1 slow pass | — |
| T12 Pipeline service | `pytest tests/unit/test_pipeline_service.py` | 11/11 pass | — |
| T13 Worker | `pytest tests/unit/test_worker.py`; real arq worker + Redis processed a 2-invoice PDF → completed in 0.16 s | 4/4 pass | — |
| T14–T15 API (spec 04) | `pytest tests/api` (auth, upload limits, traversal, duplicates, results, corrections audit, reprocess, search, metrics) | 25/25 pass (incl. 429 on the 31st upload/minute) | — |
| Backend suite | `pytest -q`; `ruff check app tests` | 162 passed; lint clean | — |
| T16 Cross-verification (spec 08) | `pytest tests/unit/test_reconciliation.py tests/api/test_reconciliation_api.py` (PDF↔Excel, PDF↔PDF, normalisation, OCR slips, duplicates) | 14/14 pass | — |
| T17 Web: upload + live monitor (spec 06) | `npm test` (dropzone validation, table reprocess/progress/empty state, status stamps); `npm run build`; `npm run lint` | 9/9 pass; build + lint clean | Live browser check deferred to T19 |
| T18 Web: inspector, corrections, review (spec 06) | `npm test` (null→Not found, only changed fields/lines sent, approve with edits, confidence chips + evidence, errors before warnings, sheet table parser); build + lint | 19/19 pass | Live browser check in T19 |
