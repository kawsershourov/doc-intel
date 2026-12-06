# Roadmap

What comes next, in the order I would do it, with the reason for each. Items come from the evaluation, the known limitations and the final code review.

## Next (before real use)

1. **Run the evaluation with Claude** (`make eval-llm`) and compare it with the rule-based baseline in the same report. The LLM path is covered by tests with stubbed clients, but its accuracy has not been measured live.
2. **Evaluate on real documents.** Label 100–200 real invoices from the team's own suppliers. Synthetic data has three layouts and clean English; real mail has more of both and less of the second.
3. **Replace the browser-held API key** with a server-side proxy (Next.js route handlers) or session authentication, and add per-user identity so corrections record who made them without a free-text name.
4. **Tighten the total tolerance.** Today it is max(0.01, 0.5 %). Make it configurable per currency, with an absolute cap so large invoices cannot hide differences.
5. **Make duplicate detection order-independent.** Use a unique constraint on (normalised number, supplier) with a "possible duplicate" link, so two copies processed at the same moment still find each other.

## Later

- **Split huge PDFs across workers.** Segment first, then queue one job per invoice range, so a 1,000-page file uses every worker instead of one.
- **Object storage** (S3 or GCS) behind the storage module, with presigned URLs for the original-file preview.
- **More OCR languages and layout-aware OCR** for tables (cell positions instead of plain text lines), which mainly helps line items on scans.
- **Supplier profiles.** Remember each supplier's layout, currency and tax rate, and flag invoices that deviate.
- **Review workflow:** assignment, bulk approve, comments, and export of approved invoices to the accounting system (CSV, or an ERP connector).
- **Observability:** structured logs with document ids, Prometheus metrics for queue depth and stage durations, and alerts on rising failure rates.
- **Prompt caching and batching** for LLM calls on large multi-invoice files, to cut cost.
