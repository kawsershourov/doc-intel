## How to read these numbers

- **What was run.** Only the rule-based `heuristic` provider was measured. The build machine had no Claude or OpenAI credentials (`ANTHROPIC_API_KEY` was set but empty), so no LLM run exists yet. The runner supports one unchanged: `make eval-llm` adds a column to every table above. Until then, these figures are the **floor**, the offline fallback, not the accuracy of the intended Claude configuration.
- **Same code path as production.** Every file goes through upload-time type detection and then `run_pipeline` (OCR, segmentation, extraction, grounding, validation, duplicate lookup, embedding) against a fresh `docintel_eval` database. Only the queue is bypassed. Files run one at a time in label order, so duplicates are detected the way they would be in production. Times are wall-clock per document on the machine above, from detection to indexing, with the embedding model already loaded.
- **Scoring.** Text fields are compared case- and whitespace-insensitively. Supplier and customer pass at a fuzzy token-set ratio of 90 or more. Money must match to the cent and dates must be equal. A null label requires a null prediction: that is a correct abstention, and a value there counts as a hallucination. Line items match one-to-one on amount (± 0.01) and description similarity (≥ 80), and F1 is averaged over invoices that have line items (spreadsheet registers have none). The 1,000-page PDF is reported on its own row so its 250 similar invoices do not swamp the 125 varied ones.

## Findings

1. **Layout decides rule-based accuracy.**
   - By layout:

     | Layout | Field accuracy | Invoices |
     |---|---|---|
     | Classic (labelled "Invoice No:", "From:", "Total:") | 96.5% | 18 |
     | Receipt | 81.6% | 19 |
     | Modern two-column (labels above or beside values, "Billed to", "Amount due") | 23.5% | 17 |

   - By file type, the classic layout scores 100% as digital PDF, 100% as a scanned PDF, 95.8% as fax TIFF and 83.3% as a phone photo. OCR costs little; the layout costs almost everything.
   - The modern layout is the case the LLM provider exists for, and the first thing an LLM run should confirm.
2. **Spreadsheets are exact.** XLSX, XLS and CSV score 100% on every field: registers, multi-sheet workbooks, line-item sheets, `;` and tab delimiters, and cp1252 and UTF-8-BOM encodings. They are mapped column by column without an LLM.
3. **No hallucinations, but the sample is small.** The rule-based extractor produced no value where the label is null. There are only 2 such fields in the dataset (the planted missing customers), so this needs the LLM run and real data before it means much.
4. **Every unreadable or damaged file failed with the right code.** All 5 failed as labelled: `CORRUPT_FILE` for the truncated PDF and the broken XLSX, `ENCRYPTED_PDF`, `EMPTY_FILE`, and `UNSUPPORTED_TYPE` for text renamed to `.pdf`. No file failed unexpectedly.
5. **Validation catches planted defects.**
   - Duplicates, line-sum errors and missing customers were flagged every time.
   - Two of the six wrong totals were not flagged as `TOTAL_MISMATCH`. Both are modern-layout invoices where the heuristic could not read the totals at all, so there was nothing to compare. Both still reached review through `MISSING_FIELD` and low-confidence flags.
   - The remaining arithmetic alarms on clean invoices all come from phone photos (two of the three low-quality ones and one normal one), where OCR misread an amount, for example a decimal comma read as a digit. There the alarm is right: the extracted numbers really are inconsistent, and the invoice should go to a person.
   - The one planted defect that did **not** reach the review queue is a missing customer in a spreadsheet. It was flagged (`MISSING_FIELD`), but customer is an optional field, so the rules raise a warning, which by design does not queue an invoice. If a missing customer should block approval, make it an error in `validation/rules.py`.
6. **Review load is all from document pages.** None of the 61 clean spreadsheet invoices went to review; all 49 clean invoices read from PDF pages, scans and photos did. This is deliberate: the rule-based extractor reports a fixed confidence of 0.6, below the 0.7 review threshold, so nothing it reads from a page is trusted without a person. How much an LLM provider, with real per-field confidence, cuts this load is the main question for the LLM run.
7. **The 1,000-page PDF.** The final run took 93 s (10.8 pages/s) on an 8-core, 8 GB laptop. Earlier runs measured 137–140 s while the test suite was running on the same machine, so expect that range under load. 950 of its pages have a text layer and 50 are scanned page images, OCR'd at 300 DPI in parallel. Memory stayed flat because pages are processed in batches of 16. All 250 invoices were found with the right page ranges.

## Bugs the first run found, and what changed

The first full run (kept at `docs/eval/history/heuristic-first-run.json`) exposed four generic defects. Each was reproduced with a new failing unit test, using strings written for the test rather than copied from the dataset, then fixed and re-measured. Results:

| | First run | Final |
|---|---|---|
| Field accuracy | 81.1% | 86.3% |
| Invoices not found | 2 (plus 4 in the 1,000-page PDF) | 0 |
| False `TOTAL_MISMATCH` alarms on clean invoices | 17 of 110 | 2 of 110 |

The four defects:

1. **Glued numbers.** `parse_money` turned "VAT 15% 1,045.08" into 151,045.08, because it joined every digit in the string. Grounding uses the same parser on the evidence quote, so this also weakened the anti-hallucination check. It now reads exactly one number, ignores percentages, and returns null rather than guess when a string holds two amounts.
2. **Tax rate read as part of the tax amount** in the rule-based extractor ("VAT 15% …").
3. **Line items ending in a currency sign** ("160,39 €") were dropped by the rule-based line parser.
4. **A scanned page whose invoice number OCR garbled** ("SI053855" read as "S$I053855") was treated as a continuation page, which merged two invoices. A page that carries an "Invoice No" label now always starts a new invoice.

The final code review then found that a label word such as "INVOICE" or "DATE" could be read as the invoice number (on the modern layout's header row), plus weaknesses in grounding and in the money parser. Those fixes, each with its own new unit test, raised invoice-number accuracy from 87.2% to 95.2% and the modern layout from 16.2% to 23.5%; nothing else moved.

Fixing bugs found on the evaluation set carries a risk of tuning to that set. The fixes are format rules (number parsing, currency signs, a header label) rather than anything specific to one layout, but the honest test is new data. The modern layout was deliberately **not** "fixed" with more rules; that is the LLM's job.

## Limitations

- **Synthetic data.** The dataset is generated with seed 42 and has 3 layouts, built-in word lists, English only, clean fonts and simulated degradation (noise, blur, 1–4° rotation, uneven lighting). Real invoices have more layouts, logos, stamps, handwriting and tables that span pages. Treat these numbers as a regression baseline, not a forecast of production accuracy.
- **Same author.** The generator, the labels and the extractor were written by the same agent. The labels come from the generator's own data, not from reading the documents, so they are correct by construction. But the layouts may share blind spots with the rules.
- **Small samples** for some measures: 2 null fields for hallucination, 3–6 planted defects of each kind, and 3 low-quality photos.
- **One machine** (8 GB RAM, 8 cores, Apple silicon). Timings include OCR at 300 DPI and local embeddings; LLM latency is not included, because no LLM run exists yet.
