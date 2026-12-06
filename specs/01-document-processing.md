# Spec 01 — Document Processing (Task 1)

Accept PDF, JPG, PNG, TIFF, XLSX, XLS, CSV (multiple per request). Extract text from digital PDFs, OCR scanned pages and images, parse spreadsheets.

## Acceptance criteria
- [ ] File type is decided from magic bytes, not the extension; a PNG named `.pdf` is treated as PNG.
- [ ] Unsupported binary → `UNSUPPORTED_TYPE`; 0-byte → `EMPTY_FILE`; truncated/garbled → `CORRUPT_FILE`; password-protected PDF → `ENCRYPTED_PDF`; over size → `TOO_LARGE`; over 2000 pages → `TOO_MANY_PAGES`.
- [ ] A digital PDF page uses its text layer; a page with < 30 non-whitespace chars is rendered at 300 DPI and OCR'd.
- [ ] Multi-page PDFs and multi-frame TIFFs yield one page record per page, in order.
- [ ] Noisy (Gaussian noise 0.15) and rotated (≤ 4°) invoice images still yield the invoice number via OCR.
- [ ] Every sheet of a workbook is parsed; a header row below title rows is found.
- [ ] CSV with `;` delimiter and cp1252 encoding parses.
- [ ] A PDF containing several invoices is segmented into one page-range per invoice.
- [ ] A single bad page does not fail a document (warning recorded).
- [ ] 1000-page PDFs are processed in page batches with progress reported.
