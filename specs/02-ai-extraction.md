# Spec 02 — AI Information Extraction (Task 2)

Fields: invoice_number, invoice_date, supplier_name, customer_name, subtotal, tax, total, currency, line_items[description, quantity, unit_price, amount].

## Acceptance criteria
- [ ] Output is JSON validated by a Pydantic schema; each scalar field has `value`, `confidence` (0–1), `evidence`.
- [ ] A field not present in the document is `null` — never guessed or computed.
- [ ] A value whose evidence is not found in the source text is nulled and flagged `UNGROUNDED_VALUE`.
- [ ] Provider is configurable: `LLM_PROVIDER=anthropic|openai|heuristic`.
- [ ] Transient provider errors are retried (2 retries, exponential backoff); exhaustion → `EXTRACTION_FAILED`.
- [ ] Money parses `1,234.56`, `1.234,56`, `€ 99,90`, `(12.00)`; dates parse ISO, `dd/mm/yyyy` when unambiguous, and long form.
