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
| T19 Web: search + reconcile (spec 05/06/08) | `npm test` (31: highlight, findings filter, console refresh race, issue folding, quantity display); `npx playwright test` e2e (upload PDF+XLSX → wait for worker → correct total → TOTAL_MISMATCH gone → search ×3 modes → reconcile 2 matched) | 31/31 unit; e2e passed 3/3 consecutive runs | — |

### Browser check (T19, agentic step 7): 2026-12-06
Claude in Chrome was **not usable**. The connected Chrome runs on a different (Windows) machine and cannot reach this Mac's `localhost`, and exposing the dev servers to the network was not acceptable. The same check was scripted in Playwright Chromium against the live stack (API, arq worker, Next dev, heuristic provider), with screenshots reviewed by eye.

| Check | Result |
|---|---|
| Upload a mix: scanned+noisy PDF (2 invoices), rotated noisy PNG, XLSX ledger, corrupt PDF | All four accepted. Three completed; the corrupt one failed with `CORRUPT_FILE` |
| Live progress | Table polls every 2 s while work is in flight; progress bars and stamps update |
| Reprocess the failed document | Re-queued, `attempt 2`, fails again with the same clear error (as expected for a corrupt file) |
| Correct a field | Customer edited and saved; chip shows "Edited"; issue count drops; correction history lists it |
| Search: keyword / semantic / hybrid | All three return the expected invoices first (Northwind, Contoso) |
| Reconcile scanned PDF + photo against the ledger | 2 matched, 1 with different values (the seeded 999.99 total) |
| Mobile (390 px) | No horizontal page overflow on Documents, Search, Reconcile or Review |
| Console / page errors | none |

**Bugs the browser check found, each fixed test-first:**
1. Error messages leaked the server's absolute storage path to the UI and API. Now scrubbed (`test_failure_message_hides_server_paths`).
2. OCR returned nothing for lightly-noisy scans: the noise estimate is unreliable on rendered pages. Now every page is denoised; on a 24-case benchmark this read 24/24 numbers and totals, against 15/24, and ran 3.6× faster (`test_light_noise_image_is_readable`, `test_noisy_scanned_pdf_page_is_readable`).
3. An upload made while the first list request was still in flight never appeared in the queue (`shows the upload even when the first list request is still in flight`).
4. On mobile, a visually hidden table header escaped its scroll container and widened the page. The header also overflowed, and the metrics wrapped badly.
| T20 Eval dataset (spec 07) | `pytest tests/unit/test_dataset.py` (labels valid, files exist, arithmetic holds except seeded defects, duplicates point back, digital text contains labels, € / £ survive, big-PDF page ranges, corrupt files fail with the labelled code, deterministic); full generation | 8/8 pass; 58 files, 125 invoices + 250 in a 1,000-page PDF, seeded 6 TOTAL / 3 LINE / 4 DUP / 2 MISSING, in 9.9 s | — |
| T21 Evaluation runner + report (spec 07) | `pytest tests/unit/test_eval_metrics.py` (16: field rules incl. null-vs-null, line F1, percentiles, summary rates, review routing, label pairing); bug fixes test-first: `test_parse_money_reads_one_number_only`, `test_heuristic_tax_rate_is_not_part_of_the_amount`, `test_heuristic_line_items_with_currency_symbols`, `test_header_with_unreadable_number_still_starts_an_invoice`; full heuristic run over 57 files + 1,000-page PDF | all pass; report in docs/evaluation-report.md with measured numbers | **Anthropic/OpenAI evaluation not run: no credentials** (`make eval-llm`) |
| T22 Docs + deliverables | README, architecture (mermaid component + sequence), database-schema (ERD + indexes), test-results (real output), ai-disclosure (verbatim runtime prompt + schema), walkthrough-script, requirements traceability, roadmap, docker-compose + Dockerfiles; every file and test name the docs cite was checked against the repo | `make test` green (226 + 1 slow + 31), e2e 1/1, ruff + eslint clean, `npm run build` ok | **docker-compose / Dockerfiles untested (no Docker)**; video and GitHub push are the developer's |
| Final review fix pass | Fresh whole-branch review on the most capable model; 2 critical and 8 important findings fixed, each with a test that failed first. C1: label words read as invoice numbers. C2: documents stuck in `processing`. I1: grounding of dates, numbers and amounts. I2: money signs and grouping. I3: reprocess deleted corrections. I4: "Amount" column. I5: spreadsheet date order. I6: OCR pool crash. I7: default rate limit not enforced. I8: key and size checked before the body. Evaluation rerun. | Backend 267 + 1 slow, 94 % coverage (greenlet-aware tracing; it had read 90 %); frontend 32; e2e 1/1 against the new API and worker; ruff, eslint and build clean. Field accuracy 85.3 % → 86.3 % (invoice number 87.2 % → 95.2 %); nothing else moved | Ambiguous numeric dates in document text still follow a fixed rule (ruling); 11 minors deferred (ledger) |
| Walkthrough video | Playwright drove the live system on an empty demo database (heuristic provider) through the 13 shots of `docs/walkthrough-script.md`; macOS `say` narration muxed with ffmpeg; frames inspected | `docs/media/walkthrough.mp4`: 5:31, 1440×900 H.264 + AAC, 16.7 MB. GitHub architecture diagram fixed along the way | Synthesized voice, not the developer's |
