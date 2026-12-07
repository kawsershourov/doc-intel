# Walkthrough video script (5–7 minutes)

A shot list for recording the demo. The times are targets; the spoken lines are suggestions, so say them in your own words.

A recording made from this script is in [`docs/media/walkthrough.mp4`](media/walkthrough.mp4). It is an automated take with a synthesized voice (see the AI disclosure); re-record it in your own voice if you prefer.

## Before recording

1. Start the stack in three terminals (see the README): `make api`, `make worker`, `make web`. Open http://localhost:3000 and http://localhost:8000/docs in two tabs.
2. Pick an LLM provider. With a key in `backend/.env`, use `LLM_PROVIDER=anthropic`; without one, `LLM_PROVIDER=heuristic` still runs the whole flow. Say which one you are using on camera.
3. Use a database with no earlier uploads, so the counts on screen come only from the demo files.
4. Have these files ready in one folder; they all come from `backend/eval/dataset/sample/` and `backend/eval/dataset/files/`:
   - `digital-09-classic.pdf` (clean digital invoice)
   - `scanned-05-classic.pdf` (scanned, noisy, rotated)
   - a `photo-*.jpg` (phone photo)
   - `ledger-01-multisheet.xlsx` and `export-00.csv` (spreadsheets)
   - `corrupt-encrypted.pdf` and `corrupt-truncated.pdf` (failures on purpose)
   - `big-1000-pages.pdf` (optional, for the scale shot)
5. Close notifications and use a 1440 × 900 window.

## Shot list

| Time | On screen | Say |
|---|---|---|
| 0:00–0:30 | The README's first screen, then the architecture diagram in `docs/architecture.md` | The problem: finance staff retype invoices and check the maths by hand. This system takes PDFs, scans, photos and spreadsheets, extracts the invoice fields with an LLM, checks them, and sends only the doubtful ones to a person. Walk the diagram once: web, API, queue, worker, Postgres with pgvector. |
| 0:30–1:30 | **Documents** page. Drag all the prepared files onto the drop zone at once | Uploads return immediately and processing happens in the background. Point at the progress bars and the status stamps changing from Queued to Processing to Done. The two corrupt files fail with clear codes (`ENCRYPTED_PDF`, `CORRUPT_FILE`) instead of crashing anything. |
| 1:30–2:00 | The metrics strip above the table | Documents, in progress, invoices extracted, waiting for review, success rate and average time per document. These come from `GET /api/metrics`. |
| 2:00–3:15 | Open the scanned PDF. Left: the original; switch to "Text by page". Right: the invoice card | Every field shows a confidence chip; hover one to see the evidence quote the value came from. A value the model cannot point to in the text is dropped, so there are no invented numbers. Show the line items and the validation list. |
| 3:15–4:00 | Edit a wrong value (for example the total), save, then show the correction history | The correction is stored with the old and new values and the reviewer's name, then the invoice is re-validated: the error clears. Click **Approve**. |
| 4:00–4:30 | **Review** page | The queue holds only invoices with errors, low confidence or possible duplicates. Approved ones leave the queue. |
| 4:30–5:15 | **Search**: type a supplier name in Keyword mode, then a phrase such as "office cleaning" in Semantic mode, then Hybrid. Open Filters and set an amount range | Keyword search uses Postgres full text; semantic search uses local embeddings in pgvector; hybrid fuses both rankings. |
| 5:15–6:00 | **Reconcile**: put the scanned PDF and the photo on the left and the spreadsheet on the right; run it | Invoices are matched by number and supplier, with fuzzy matching for OCR slips. Show matched rows, a value that differs, and invoices missing on one side. This is the PDF↔Excel cross-check finance does by hand today. |
| 6:00–6:30 | Terminal: `make test` output, then `docs/evaluation-report.md` | Tests on every layer. The evaluation runs a labelled dataset through the real pipeline and reports field accuracy, line-item F1, hallucination rate, validation recall and timings, including the 1,000-page PDF. Mention one weakness the report shows, honestly. |
| 6:30–7:00 | The README's "Known limitations" and "Roadmap" | What is next: splitting one huge PDF across workers, S3 storage, a server-side proxy for the API key. Close. |

## If something goes wrong on camera

- **A document is stuck in Queued:** the worker isn't running. Start `make worker`; queued jobs are picked up.
- **Search shows nothing:** wait for Done; invoices are indexed in the last pipeline stage.
- **The LLM provider errors:** the document shows `EXTRACTION_FAILED` with the provider's message. Switch `LLM_PROVIDER=heuristic`, restart the worker, and click **Reprocess**.
