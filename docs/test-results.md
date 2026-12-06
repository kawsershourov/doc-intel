# Test results

Real output from the build machine (macOS, Apple silicon, 8 cores, 8 GB RAM; Python 3.12.16, Node 26.10), run on 2026-12-06 at commit `4f9d64c` with the documentation added in this branch. Rerun with `make test`, `make e2e` and `make lint`.

| Suite | Command | Result |
|---|---|---|
| Backend unit + API (Postgres `docintel_test`, no network) | `cd backend && pytest --cov=app` | **226 passed**, 1 deselected (the slow test below); coverage **90 %** |
| Backend slow test (real fastembed model) | `pytest -m slow` | **1 passed** (`test_fastembed_semantic_quality`) |
| Lint | `ruff check app tests eval` | clean |
| Frontend unit (Vitest + Testing Library) | `cd frontend && npm test` | **31 passed** in 8 files |
| Frontend lint and build | `npm run lint && npm run build` | clean; build succeeded |
| End to end (Playwright, Chromium, real API + worker + Postgres + Redis, heuristic provider) | `npx playwright test` | **1 passed** (11.2 s) |
| Evaluation (labelled dataset, real pipeline) | `make eval` | see [evaluation-report.md](evaluation-report.md) |

## Backend tests by file

| File | Tests | Covers |
|---|---|---|
| `unit/test_detect.py` | 12 | detection of every type from magic bytes, spoofed extensions, empty and unknown files, a ZIP that isn't XLSX, binary named `.csv` |
| `unit/test_pdf.py` | 8 | text layer, OCR fallback, mixed PDFs, encrypted, corrupt and truncated files, page cap, progress callbacks |
| `unit/test_ocr.py` | 12 | noisy, light-noise and rotated images, noisy scanned PDF, multi-page TIFF, confidence |
| `unit/test_spreadsheet.py` | 10 | multi-sheet XLSX, XLS, CSV with `;` and cp1252, header-row detection, column synonyms, empty sheets, corrupt XLSX, registers and line-item sheets |
| `unit/test_segment.py` | 12 | multi-invoice PDFs, continuation pages, repeated headers, garbled invoice numbers |
| `unit/test_extraction_schema.py` | 40 | money and date parsing in every convention, one-number rule, currency detection, schema |
| `unit/test_extract.py` | 26 | prompt rules, strict schema, grounding (invented values nulled), retries, Claude and OpenAI providers with stubbed SDKs (structured output, bad JSON, refusals), provider switch, heuristic rules |
| `unit/test_validation.py` | 13 | every validation rule, tolerance, review routing |
| `unit/test_pipeline_service.py` | 12 | full pipeline on a database: digital, multi-invoice and XLSX files, corrupt file, maths error, duplicate invoice and duplicate file, idempotent rerun, partial extraction failure, scrubbed paths |
| `unit/test_search.py` | 9 | keyword, semantic, hybrid (RRF), filters |
| `unit/test_reconciliation.py` | 11 | matching, fuzzy OCR folding, field mismatches, missing and duplicate invoices |
| `unit/test_worker.py` | 4 | task runs the pipeline, retries then gives up, startup context, unique job ids |
| `unit/test_models.py`, `test_config.py` | 5 | schema, generated tsvector, settings |
| `unit/test_dataset.py` | 8 | evaluation dataset generator: labels, arithmetic, corrupt files, determinism |
| `unit/test_eval_metrics.py` | 16 | evaluation scoring rules |
| `api/test_documents_api.py` | 13 | auth 401, multiple and mixed uploads, unsupported, too large, too many files, same file twice, path traversal in names, status and progress, results, list filters, original file, rate limit 429 |
| `api/test_invoices_api.py` | 7 | corrections re-validate, approval allowed only without errors, 422 for unknown fields and bad numbers, line items replaced and logged, review queue |
| `api/test_jobs_search_api.py` | 5 | reprocess one or all failed, 409 while processing, search modes, metrics |
| `api/test_reconciliation_api.py` | 3 | create, list, read, input errors |

## Coverage (pytest --cov=app)

```text
Name                                             Stmts   Miss  Cover
--------------------------------------------------------------------
app/__init__.py                                      0      0   100%
app/api/__init__.py                                  0      0   100%
app/api/deps.py                                     15      2    87%
app/api/routes/__init__.py                           0      0   100%
app/api/routes/documents.py                         90     27    70%
app/api/routes/health.py                            20      4    80%
app/api/routes/invoices.py                          66     16    76%
app/api/routes/jobs.py                              43     19    56%
app/api/routes/reconciliation.py                    67     18    73%
app/api/routes/search.py                            22      1    95%
app/api/schemas.py                                  82      0   100%
app/config.py                                       33      0   100%
app/db/__init__.py                                   0      0   100%
app/db/models.py                                   140      0   100%
app/db/session.py                                   13      3    77%
app/extraction/__init__.py                           0      0   100%
app/extraction/extract.py                           20      1    95%
app/extraction/grounding.py                         47      2    96%
app/extraction/money.py                             80      6    92%
app/extraction/prompts.py                           45      4    91%
app/extraction/providers/__init__.py                 0      0   100%
app/extraction/providers/anthropic_provider.py      43     11    74%
app/extraction/providers/base.py                    19      1    95%
app/extraction/providers/heuristic.py               40      1    98%
app/extraction/providers/openai_provider.py         33     11    67%
app/extraction/schema.py                            30      0   100%
app/extraction/spreadsheet_invoices.py              67      3    96%
app/main.py                                         50     11    78%
app/processing/__init__.py                           0      0   100%
app/processing/detect.py                            43      3    93%
app/processing/image.py                             16      1    94%
app/processing/ocr.py                               68      6    91%
app/processing/pdf.py                               59      5    92%
app/processing/pipeline.py                          22      0   100%
app/processing/segment.py                           34      0   100%
app/processing/spreadsheet.py                      131     15    89%
app/processing/types.py                             44      0   100%
app/reconciliation/__init__.py                       0      0   100%
app/reconciliation/matcher.py                      129      3    98%
app/search/__init__.py                               0      0   100%
app/search/embeddings.py                            41      7    83%
app/search/service.py                              107      3    97%
app/security.py                                     15      0   100%
app/services/__init__.py                             0      0   100%
app/services/corrections.py                         94     19    80%
app/services/documents.py                           59      2    97%
app/services/pipeline_service.py                   174      8    95%
app/validation/__init__.py                           0      0   100%
app/validation/duplicates.py                        19      0   100%
app/validation/rules.py                             57      1    98%
app/worker/__init__.py                               0      0   100%
app/worker/tasks.py                                 55      0   100%
--------------------------------------------------------------------
TOTAL                                             2232    214    90%
```

The lowest figures are the two hosted LLM providers (67–74 %): the untested lines are SDK error branches that need a live API to trigger. `db/session.py` and `main.py` are exercised through the API tests, but their startup and shutdown hooks are not.

## Frontend unit tests (Vitest)

```text
 ✓ tests/highlight.test.tsx > highlight > wraps each query term, case-insensitively
 ✓ tests/highlight.test.tsx > highlight > treats regex characters in the query as text
 ✓ tests/highlight.test.tsx > highlight > returns the text untouched for an empty query
 ✓ tests/FindingsTable.test.tsx > FindingsTable > shows problems first and hides matches until asked
 ✓ tests/FindingsTable.test.tsx > FindingsTable > filters by kind from the summary chips
 ✓ tests/FindingsTable.test.tsx > FindingsTable > says plainly when the two sides agree
 ✓ tests/IssueList.test.tsx > IssueList > folds low-confidence warnings into one line naming the fields
 ✓ tests/IssueList.test.tsx > IssueList > reports a clean invoice
 ✓ tests/UploadDropzone.test.tsx > UploadDropzone > rejects unsupported extension
 ✓ tests/UploadDropzone.test.tsx > UploadDropzone > accepts multiple valid files
 ✓ tests/UploadDropzone.test.tsx > UploadDropzone > passes valid files through and reports the rejected ones
 ✓ tests/UploadDropzone.test.tsx > UploadDropzone > accepts files from the file picker
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > shows null field as Not found
 ✓ tests/DocumentTable.test.tsx > DocumentTable > offers Reprocess only on failed rows and passes the id
 ✓ tests/DocumentTable.test.tsx > DocumentTable > shows page progress while processing
 ✓ tests/DocumentTable.test.tsx > DocumentTable > links each filename to its detail page
 ✓ tests/DocumentTable.test.tsx > DocumentTable > tells the user what to do when there are no documents
 ✓ tests/DocumentTable.test.tsx > StatusBadge > labels each status in plain words
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > submits only changed fields
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > disables Save until something changes
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > marks low-confidence fields and exposes the evidence
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > sends edited line items, and only when they changed
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > approves with any pending edits
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor > lists errors before warnings
 ✓ tests/InvoiceEditor.test.tsx > InvoiceEditor number display > shows quantities without padded zeros
 ✓ tests/DocumentsConsole.test.tsx > DocumentsConsole > refreshes the queue after an upload so new documents appear
 ✓ tests/DocumentsConsole.test.tsx > DocumentsConsole > shows the upload even when the first list request is still in flight
 ✓ tests/sheet.test.ts > parseSheetText > rebuilds the table the backend flattened
 ✓ tests/sheet.test.ts > parseSheetText > keeps '; ' inside a value when the next part is not a column
 ✓ tests/sheet.test.ts > parseSheetText > returns null for text that is not a flattened sheet
 ✓ tests/DocumentsConsole.test.tsx > DocumentsConsole > keeps polling while a document is still being processed
```

## End-to-end (Playwright)

```text
  ✓  1 [chromium] › e2e/upload.spec.ts:10:1 › upload, correct, search and reconcile (6.3s)
  1 passed (11.2s)
```

The test uploads a generated two-invoice PDF and an XLSX ledger. It waits for processing, opens the document, checks the planted total error is shown, corrects the total, and confirms the errors clear and the correction history records it. It then searches in all three modes and reconciles the PDF against the ledger: 2 matched, 0 field mismatches.

## Browser check

The Claude in Chrome extension available was connected to a browser on another machine, so it could not reach this machine's `localhost`. Instead, a scripted Chromium walkthrough (Playwright) covered every page at desktop and at 390 px mobile width: upload of a mixed batch, failures with codes, reprocess, correction, approval, search and reconciliation. It found and fixed four bugs (recorded in `tasks/completed.md`): an upload race, server paths in error messages, empty OCR on noisy scans, and mobile overflow.

## Not tested

- **Live Claude and OpenAI calls.** No credentials on the build machine. Both providers are tested with stubbed SDK clients; run `make eval-llm` with a key to measure them.
- **`docker-compose.yml` and the Dockerfiles.** No Docker on the build machine; they are provided for reviewers and marked untested.
- **Several workers in parallel against one Redis.** The design supports it, but only one worker was run.
- **Browsers other than Chromium**, and screen readers beyond the accessible names the tests assert.
