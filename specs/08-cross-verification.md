# Spec 08 — Cross-verification (PDF↔PDF, PDF↔Excel)

## Acceptance criteria
- [ ] Two sets of documents (left, right) can be reconciled.
- [ ] Invoices match on normalized invoice number + normalized supplier (`INV-0042` = `inv 42`, `Acme Ltd` = `ACME Limited`).
- [ ] Reports: matched, field_mismatch (date, subtotal, tax, total, currency, line count), missing_in_left/right, duplicates within a side.
- [ ] Runs are stored and retrievable via API and shown in the UI.
