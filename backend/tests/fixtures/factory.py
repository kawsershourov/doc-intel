"""Builders for realistic test documents (PDF, images, spreadsheets).

Shared by unit tests, API tests and the evaluation dataset generator.
"""

from __future__ import annotations

import csv
import io
import random
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SAMPLE_INVOICE: dict[str, Any] = {
    "invoice_number": "INV-2026-0042",
    "invoice_date": "2026-03-05",
    "supplier_name": "Acme Supplies Ltd",
    "customer_name": "Globex Corporation",
    "subtotal": "150.00",
    "tax": "22.50",
    "total": "172.50",
    "currency": "USD",
    "line_items": [
        {"description": "Steel Widget", "quantity": "2", "unit_price": "50.00", "amount": "100.00"},
        {"description": "Copper Bracket", "quantity": "1", "unit_price": "50.00", "amount": "50.00"},
    ],
}

_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in _FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def invoice_lines(inv: dict[str, Any]) -> list[str]:
    """Plain-text rendering of an invoice; keys missing from `inv` are omitted."""
    cur = inv.get("currency") or ""
    lines = ["INVOICE"]
    if inv.get("invoice_number"):
        lines.append(f"Invoice No: {inv['invoice_number']}")
    if inv.get("invoice_date"):
        lines.append(f"Invoice Date: {inv['invoice_date']}")
    if inv.get("supplier_name"):
        lines.append(f"From: {inv['supplier_name']}")
    if inv.get("customer_name"):
        lines.append(f"Bill To: {inv['customer_name']}")
    lines.append("")
    if inv.get("line_items"):
        lines.append("Description    Qty    Unit Price    Amount")
        for li in inv["line_items"]:
            lines.append(f"{li['description']}    {li['quantity']}    {li['unit_price']}    {li['amount']}")
        lines.append("")
    if inv.get("subtotal") is not None:
        lines.append(f"Subtotal: {inv['subtotal']}")
    if inv.get("tax") is not None:
        lines.append(f"Tax: {inv['tax']}")
    if inv.get("total") is not None:
        lines.append(f"Total: {inv['total']} {cur}".rstrip())
    if cur:
        lines.append(f"Currency: {cur}")
    return lines


def render_invoice_image(inv: dict[str, Any], *, noise: float = 0.0, rotate: float = 0.0,
                         blur: float = 0.0, width: int = 1700, font_size: int = 34,
                         seed: int = 0) -> Image.Image:
    """Render an invoice to a grayscale page image (A4-ish at ~200 DPI)."""
    img = Image.new("L", (width, int(width * 1.3)), 255)
    draw = ImageDraw.Draw(img)
    font = _font(font_size)
    y = 100
    for line in invoice_lines(inv):
        draw.text((100, y), line, fill=0, font=font)
        y += int(font_size * 1.6)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    if rotate:
        img = img.rotate(rotate, expand=True, fillcolor=255)
    if noise:
        rng = np.random.default_rng(seed)
        arr = np.asarray(img, dtype=np.float32)
        arr = arr + rng.normal(0, 255 * noise, arr.shape)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return img


def make_invoice_image(path: Path, inv: dict[str, Any] | None = None, fmt: str = "PNG", *,
                       noise: float = 0.0, rotate: float = 0.0, blur: float = 0.0,
                       quality: int = 90) -> Path:
    img = render_invoice_image(inv or SAMPLE_INVOICE, noise=noise, rotate=rotate, blur=blur)
    kwargs: dict[str, Any] = {"quality": quality} if fmt.upper() in ("JPEG", "JPG") else {}
    img.convert("RGB" if fmt.upper() in ("JPEG", "JPG") else "L").save(path, fmt.upper().replace("JPG", "JPEG"), **kwargs)
    return path


def make_tiff(path: Path, invoices: list[dict[str, Any]]) -> Path:
    frames = [render_invoice_image(inv) for inv in invoices]
    frames[0].save(path, "TIFF", save_all=True, append_images=frames[1:], compression="tiff_deflate")
    return path


def make_invoice_pdf(path: Path, invoices: list[dict[str, Any]] | None = None, *, scanned: bool = False,
                     scanned_pages: set[int] | None = None, noise: float = 0.0, rotate: float = 0.0,
                     continuation: dict[int, int] | None = None) -> Path:
    """Build a PDF with one page per invoice.

    scanned=True makes every page image-only; scanned_pages selects specific 0-based pages.
    continuation maps invoice index -> number of extra continuation pages (no invoice header).
    """
    invoices = invoices or [SAMPLE_INVOICE]
    continuation = continuation or {}
    doc = pymupdf.open()
    page_idx = 0
    for i, inv in enumerate(invoices):
        page_texts = ["\n".join(invoice_lines(inv))]
        for c in range(continuation.get(i, 0)):
            page_texts.append(f"Terms and conditions (page {c + 2})\nPayment due within 30 days.\n"
                              "Late payments incur 1.5% monthly interest. Thank you for your business.")
        for text in page_texts:
            page = doc.new_page(width=595, height=842)
            as_image = scanned or (scanned_pages is not None and page_idx in scanned_pages)
            if as_image:
                img = _text_image(text, noise=noise, rotate=rotate, seed=page_idx)
                buf = io.BytesIO()
                img.save(buf, "PNG")
                page.insert_image(page.rect, stream=buf.getvalue())
            else:
                page.insert_text((50, 60), text, fontsize=11, fontname="helv")
            page_idx += 1
    doc.save(path)
    doc.close()
    return path


def _text_image(text: str, *, noise: float, rotate: float, seed: int) -> Image.Image:
    inv_like = {"_raw": text}
    img = Image.new("L", (1654, 2339), 255)  # A4 @ 200 DPI
    draw = ImageDraw.Draw(img)
    font = _font(34)
    y = 120
    for line in inv_like["_raw"].split("\n"):
        draw.text((120, y), line, fill=0, font=font)
        y += 55
    if rotate:
        img = img.rotate(rotate, expand=False, fillcolor=255)
    if noise:
        rng = np.random.default_rng(seed)
        arr = np.asarray(img, dtype=np.float32) + rng.normal(0, 255 * noise, (img.height, img.width))
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return img


def make_xlsx(path: Path, sheets: dict[str, list[list[Any]]]) -> Path:
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(path)
    return path


def make_xls(path: Path, rows: list[list[Any]], sheet: str = "Sheet1") -> Path:
    import xlwt

    wb = xlwt.Workbook()
    ws = wb.add_sheet(sheet)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            ws.write(r, c, v)
    wb.save(str(path))
    return path


def make_csv(path: Path, rows: list[list[Any]], *, delimiter: str = ",", encoding: str = "utf-8") -> Path:
    with open(path, "w", newline="", encoding=encoding) as f:
        csv.writer(f, delimiter=delimiter).writerows(rows)
    return path


def register_rows(invoices: list[dict[str, Any]]) -> list[list[Any]]:
    """Spreadsheet 'register' layout: one row per invoice."""
    header = ["Invoice No", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"]
    rows: list[list[Any]] = [header]
    for inv in invoices:
        rows.append([inv["invoice_number"], inv["invoice_date"], inv["supplier_name"], inv.get("customer_name"),
                     float(inv["subtotal"]), float(inv["tax"]), float(inv["total"]), inv["currency"]])
    return rows


def make_invoice(n: int, *, rng: random.Random | None = None, supplier: str = "Acme Supplies Ltd",
                 currency: str = "USD") -> dict[str, Any]:
    """Deterministic, arithmetically consistent invoice number n."""
    rng = rng or random.Random(n)
    items = []
    for k in range(rng.randint(1, 4)):
        qty = rng.randint(1, 9)
        price = rng.randint(500, 50000) / 100
        items.append({"description": f"Item {chr(65 + k)}{n}", "quantity": str(qty),
                      "unit_price": f"{price:.2f}", "amount": f"{qty * price:.2f}"})
    subtotal = sum(float(i["amount"]) for i in items)
    tax = round(subtotal * 0.15, 2)
    return {
        "invoice_number": f"INV-{1000 + n}",
        "invoice_date": f"2026-0{1 + n % 9}-{10 + n % 18:02d}",
        "supplier_name": supplier,
        "customer_name": "Globex Corporation",
        "subtotal": f"{subtotal:.2f}",
        "tax": f"{tax:.2f}",
        "total": f"{subtotal + tax:.2f}",
        "currency": currency,
        "line_items": items,
    }
