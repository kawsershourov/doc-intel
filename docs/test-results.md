# Test results

Real output from the build machine (macOS, Apple silicon, 8 cores, 8 GB RAM; Python 3.12.16, Node 26.10), run on 2026-12-07 after the final-review fix pass (code at commit `682c9e1`). Rerun with `make test`, `make e2e` and `make lint`.

| Suite | Command | Result |
|---|---|---|
| Backend unit + API (Postgres `docintel_test`, no network) | `cd backend && pytest --cov=app` | **268 passed**, 1 deselected (the slow test below); coverage **94 %** |
| Backend slow test (real fastembed model) | `pytest -m slow` | **1 passed** (`test_fastembed_semantic_quality`) |
| Lint | `ruff check app tests eval` | clean |
| Frontend unit (Vitest + Testing Library) | `cd frontend && npm test` | **32 passed** in 9 files |
| Frontend lint and build | `npm run lint && npm run build` | clean; build succeeded |
| End to end (Playwright, Chromium, real API + worker + Postgres + Redis, heuristic provider) | `npx playwright test` | **1 passed** (8.4 s) |
| Evaluation (labelled dataset, real pipeline) | `make eval` | see [evaluation-report.md](evaluation-report.md) |

## Backend tests by file

| File | Tests | Covers |
|---|---|---|
| `unit/test_detect.py` | 12 | detection of every type from magic bytes, spoofed extensions, empty and unknown files, a ZIP that isn't XLSX, binary named `.csv` |
| `unit/test_pdf.py` | 8 | text layer, OCR fallback, mixed PDFs, encrypted, corrupt and truncated files, page cap, progress callbacks |
| `unit/test_ocr.py` | 13 | noisy, light-noise and rotated images, noisy scanned PDF, multi-page TIFF, confidence, recovery after an OCR process crashes |
| `unit/test_spreadsheet.py` | 13 | multi-sheet XLSX, XLS, CSV with `;` and cp1252, header-row detection, column synonyms, empty sheets, corrupt XLSX, registers and line-item sheets, an "Amount" column as the total, day-first and month-first date columns, ambiguous dates sent to review |
| `unit/test_segment.py` | 20 | multi-invoice PDFs, continuation pages, repeated headers, garbled invoice numbers, label words never read as invoice numbers, tabular headers |
| `unit/test_extraction_schema.py` | 51 | money and date parsing in every convention, one-number rule, signs (label dashes, Unicode minus, trailing minus), `,-` amounts, currency detection, schema |
| `unit/test_extract.py` | 35 | prompt rules, strict schema, grounding (invented values nulled; dates must be dates in the text; invoice numbers exact; amounts among several numbers on a line), retries, Claude and OpenAI providers with stubbed SDKs (structured output, bad JSON, refusals), provider switch, configurable OpenAI-compatible endpoint, heuristic rules |
| `unit/test_validation.py` | 13 | every validation rule, tolerance, review routing |
| `unit/test_pipeline_service.py` | 14 | full pipeline on a database: digital, multi-invoice and XLSX files, corrupt file, maths error, duplicate invoice and duplicate file, idempotent rerun, partial extraction failure, scrubbed paths, a cancelled job recorded as failed, stale documents marked lost |
| `unit/test_search.py` | 9 | keyword, semantic, hybrid (RRF), filters |
| `unit/test_reconciliation.py` | 11 | matching, fuzzy OCR folding, field mismatches, missing and duplicate invoices |
| `unit/test_worker.py` | 6 | task runs the pipeline, retries then gives up, startup context, unique job ids, crash recovery at startup and every 10 minutes |
| `unit/test_models.py`, `test_config.py` | 5 | schema, generated tsvector, settings |
| `unit/test_dataset.py` | 8 | evaluation dataset generator: labels, arithmetic, corrupt files, determinism |
| `unit/test_eval_metrics.py` | 16 | evaluation scoring rules |
| `api/test_documents_api.py` | 13 | auth 401, multiple and mixed uploads, unsupported, too large, too many files, same file twice, path traversal in names, status and progress, results, list filters, original file, rate limit 429 |
| `api/test_invoices_api.py` | 7 | corrections re-validate, approval allowed only without errors, 422 for unknown fields and bad numbers, line items replaced and logged, review queue |
| `api/test_jobs_search_api.py` | 7 | reprocess one or all failed, 409 while processing, recovery of a stuck document, 409 when corrections would be lost (unless forced), search modes, metrics |
| `api/test_request_guard.py` | 4 | 401 and 413 before the body is read, an undeclared oversized body cut off, the 300/min default limit on every route |
| `api/test_reconciliation_api.py` | 3 | create, list, read, input errors |

## Coverage (pytest --cov=app)

```text
Name                                             Stmts   Miss  Cover
--------------------------------------------------------------------
app/__init__.py                                      0      0   100%
app/api/__init__.py                                  0      0   100%
app/api/deps.py                                     15      2    87%
app/api/routes/__init__.py                           0      0   100%
app/api/routes/documents.py                         90      8    91%
app/api/routes/health.py                            20      4    80%
app/api/routes/invoices.py                          66      2    97%
app/api/routes/jobs.py                              50      0   100%
app/api/routes/reconciliation.py                    67      1    99%
app/api/routes/search.py                            22      0   100%
app/api/schemas.py                                  82      0   100%
app/config.py                                       36      0   100%
app/db/__init__.py                                   0      0   100%
app/db/models.py                                   140      0   100%
app/db/session.py                                   13      3    77%
app/extraction/__init__.py                           0      0   100%
app/extraction/extract.py                           20      1    95%
app/extraction/grounding.py                         76      3    96%
app/extraction/money.py                             94      6    94%
app/extraction/prompts.py                           45      4    91%
app/extraction/providers/__init__.py                 0      0   100%
app/extraction/providers/anthropic_provider.py      43     11    74%
app/extraction/providers/base.py                    19      1    95%
app/extraction/providers/heuristic.py               44      1    98%
app/extraction/providers/openai_provider.py         33     11    67%
app/extraction/schema.py                            30      0   100%
app/extraction/spreadsheet_invoices.py             101      7    93%
app/main.py                                         51     11    78%
app/processing/__init__.py                           0      0   100%
app/processing/detect.py                            43      3    93%
app/processing/image.py                             16      1    94%
app/processing/invoice_number.py                    32      0   100%
app/processing/ocr.py                               77      8    90%
app/processing/pdf.py                               59      5    92%
app/processing/pipeline.py                          22      0   100%
app/processing/segment.py                           33      1    97%
app/processing/spreadsheet.py                      131     15    89%
app/processing/types.py                             44      0   100%
app/reconciliation/__init__.py                       0      0   100%
app/reconciliation/matcher.py                      129      3    98%
app/search/__init__.py                               0      0   100%
app/search/embeddings.py                            41      7    83%
app/search/service.py                              107      3    97%
app/security.py                                     73      5    93%
app/services/__init__.py                             0      0   100%
app/services/corrections.py                         94      4    96%
app/services/documents.py                           59      0   100%
app/services/pipeline_service.py                   187      5    97%
app/validation/__init__.py                           0      0   100%
app/validation/duplicates.py                        19      0   100%
app/validation/rules.py                             57      1    98%
app/worker/__init__.py                               0      0   100%
app/worker/tasks.py                                 64      0   100%
--------------------------------------------------------------------
TOTAL                                             2444    137    94%
```

Coverage traces SQLAlchemy's async greenlets (`concurrency = ["greenlet", "thread"]` in `pyproject.toml`); before that setting was added, lines after a database `await` were not counted and the total read 90 %. The lowest figures are the two hosted LLM providers (67–74 %): the untested lines are SDK error branches that need a live API to trigger. `db/session.py` and `main.py` are exercised through the API tests, but their startup and shutdown hooks are not.

## Frontend unit tests (Vitest)

```text
 ✓ tests/UploadDropzone.test.tsx > UploadDropzone > rejects unsupported extension
 ✓ tests/IssueList.test.tsx > IssueList > folds low-confidence warnings into one line naming the fields
 ✓ tests/IssueList.test.tsx > IssueList > reports a clean invoice
 ✓ tests/UploadDropzone.test.tsx > UploadDropzone > accepts multiple valid files
 ✓ tests/UploadDropzone.test.tsx > UploadDropzone > passes valid files through and reports the rejected ones
 ✓ tests/UploadDropzone.test.tsx > UploadDropzone > accepts files from the file picker
 ✓ tests/FindingsTable.test.tsx > FindingsTable > shows problems first and hides matches until asked
 ✓ tests/FindingsTable.test.tsx > FindingsTable > filters by kind from the summary chips
 ✓ tests/FindingsTable.test.tsx > FindingsTable > says plainly when the two sides agree
 ✓ tests/DocumentTable.test.tsx > DocumentTable > offers Reprocess only on failed rows and passes the id
 ✓ tests/DocumentTable.test.tsx > DocumentTable > shows page progress while processing
 ✓ tests/DocumentTable.test.tsx > DocumentTable > links each filename to its detail page
 ✓ tests/DocumentTable.test.tsx > DocumentTable > tells the user what to do when there are no documents
 ✓ tests/DocumentTable.test.tsx > StatusBadge > labels each status in plain words
 ✓ tests/DocumentInspector.test.tsx > DocumentInspector > says why a reprocess was refused instead of doing nothing
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > shows null field as Not found
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > submits only changed fields
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > disables Save until something changes
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > marks low-confidence fields and exposes the evidence
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > sends edited line items, and only when they changed
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > approves with any pending edits
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > lists errors before warnings
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor number display > shows quantities without padded zeros
 ✓ tests/DocumentsConsole.test.tsx > DocumentsConsole > refreshes the queue after an upload so new documents appear
 ✓ tests/DocumentsConsole.test.tsx > DocumentsConsole > shows the upload even when the first list request is still in flight
 ✓ tests/highlight.test.tsx > highlight > wraps each query term, case-insensitively
 ✓ tests/highlight.test.tsx > highlight > treats regex characters in the query as text
 ✓ tests/highlight.test.tsx > highlight > returns the text untouched for an empty query
 ✓ tests/sheet.test.ts > parseSheetText > rebuilds the table the backend flattened
 ✓ tests/sheet.test.ts > parseSheetText > keeps '; ' inside a value when the next part is not a column
 ✓ tests/sheet.test.ts > parseSheetText > returns null for text that is not a flattened sheet
 ✓ tests/DocumentsConsole.test.tsx > DocumentsConsole > keeps polling while a document is still being processed
 Test Files  9 passed (9)
      Tests  32 passed (32)
```

## End-to-end (Playwright)

```text
  ✓  1 [chromium] › e2e/upload.spec.ts:10:1 › upload, correct, search and reconcile (6.0s)
  1 passed (8.4s)
```

The test uploads a generated two-invoice PDF and an XLSX ledger. It waits for processing, opens the document, checks the planted total error is shown, corrects the total, and confirms the errors clear and the correction history records it. It then searches in all three modes and reconciles the PDF against the ledger: 2 matched, 0 field mismatches.

## Browser check

The Claude in Chrome extension available was connected to a browser on another machine, so it could not reach this machine's `localhost`. Instead, a scripted Chromium walkthrough (Playwright) covered every page at desktop and at 390 px mobile width: upload of a mixed batch, failures with codes, reprocess, correction, approval, search and reconciliation. It found and fixed four bugs (recorded in `tasks/completed.md`): an upload race, server paths in error messages, empty OCR on noisy scans, and mobile overflow.

## Not tested

- **Live Claude and OpenAI calls.** No credentials on the build machine. Both providers are tested with stubbed SDK clients; run `make eval-llm` with a key to measure them.
- **`docker-compose.yml` and the Dockerfiles.** No Docker on the build machine; they are provided for reviewers and marked untested.
- **Several workers in parallel against one Redis.** The design supports it, but only one worker was run.
- **Browsers other than Chromium**, and screen readers beyond the accessible names the tests assert.
