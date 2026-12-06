from decimal import Decimal

from tests.api.test_documents_api import _files
from tests.fixtures.factory import make_invoice, make_invoice_pdf, make_xlsx, register_rows


async def _upload(client, path):
    return (await client.post("/api/documents", files=_files(path))).json()["documents"][0]["id"]


async def test_pdf_vs_excel_reconciliation(client, process, tmp_path):
    data = [make_invoice(i) for i in range(3)]
    sheet = [dict(d) for d in data[:2]]
    sheet[1]["total"] = f"{Decimal(sheet[1]['total']) + Decimal('50.00'):.2f}"
    pdf = await _upload(client, make_invoice_pdf(tmp_path / "batch.pdf", data))
    xlsx = await _upload(client, make_xlsx(tmp_path / "ledger.xlsx", {"Ledger": register_rows(sheet)}))
    for d in (pdf, xlsx):
        await process(d)
    r = await client.post("/api/reconciliations", json={"left_document_ids": [pdf], "right_document_ids": [xlsx]})
    assert r.status_code == 201, r.text
    body = r.json()
    assert {k: body["summary"][k] for k in ("matched", "field_mismatch", "missing_in_right")} == {
        "matched": 1, "field_mismatch": 1, "missing_in_right": 1}
    mismatch = next(f for f in body["findings"] if f["kind"] == "field_mismatch")
    assert mismatch["field"] == "total" and mismatch["invoice_number"] == data[1]["invoice_number"]
    got = (await client.get(f"/api/reconciliations/{body['id']}")).json()
    assert got["summary"] == body["summary"] and len(got["findings"]) == len(body["findings"])
    runs = (await client.get("/api/reconciliations")).json()
    assert [run["id"] for run in runs] == [body["id"]]


async def test_pdf_vs_pdf_reconciliation(client, process, tmp_path):
    a = await _upload(client, make_invoice_pdf(tmp_path / "a.pdf", [make_invoice(1), make_invoice(2)]))
    b = await _upload(client, make_invoice_pdf(tmp_path / "b.pdf", [make_invoice(2)]))
    for d in (a, b):
        await process(d)
    body = (await client.post("/api/reconciliations",
                              json={"left_document_ids": [a], "right_document_ids": [b]})).json()
    assert body["summary"]["matched"] == 1 and body["summary"]["missing_in_right"] == 1


async def test_reconciliation_validation(client, tmp_path):
    doc = await _upload(client, make_invoice_pdf(tmp_path / "x.pdf", [make_invoice(1)]))
    same = await client.post("/api/reconciliations", json={"left_document_ids": [doc], "right_document_ids": [doc]})
    assert same.status_code == 422
    empty = await client.post("/api/reconciliations", json={"left_document_ids": [], "right_document_ids": [doc]})
    assert empty.status_code == 422
    unknown = await client.post("/api/reconciliations", json={
        "left_document_ids": [doc], "right_document_ids": ["00000000-0000-0000-0000-000000000000"]})
    assert unknown.status_code == 404
