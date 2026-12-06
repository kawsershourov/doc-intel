# Spec 03 — Data Validation (Task 3)

## Acceptance criteria
- [ ] `MISSING_FIELD` (error) for missing invoice_number, invoice_date, supplier_name, total, currency; (warning) for others.
- [ ] `TOTAL_MISMATCH` when |subtotal + tax − total| > max(0.01, 0.5% of total).
- [ ] `SUBTOTAL_LINE_MISMATCH` when Σ line amounts differs from subtotal beyond tolerance.
- [ ] `LINE_AMOUNT_MISMATCH` when qty × unit_price differs from amount beyond tolerance.
- [ ] `FUTURE_DATE`, `INVALID_CURRENCY` (not ISO-4217), `NEGATIVE_AMOUNT`, `LOW_CONFIDENCE` (< 0.7).
- [ ] `DUPLICATE_INVOICE` (same normalized number + supplier) and `DUPLICATE_FILE` (same SHA-256).
- [ ] `needs_review = true` when any error, low confidence, duplicate or ungrounded value exists.
