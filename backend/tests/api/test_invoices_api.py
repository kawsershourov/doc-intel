from decimal import Decimal

from tests.api.test_documents_api import _files
from tests.fixtures.factory import make_invoice, make_invoice_pdf


async def _processed_invoice(client, process, tmp_path, inv_data, name="i.pdf"):
    pdf = make_invoice_pdf(tmp_path / name, [inv_data])
    doc_id = (await client.post("/api/documents", files=_files(pdf))).json()["documents"][0]["id"]
    await process(doc_id)
    return (await client.get(f"/api/documents/{doc_id}/results")).json()["invoices"][0]


def _wrong_total(n=11):
    data = make_invoice(n)
    data["correct_total"] = data["total"]
    data["total"] = f"{Decimal(data['total']) + Decimal('100.00'):.2f}"
    return data


async def test_patch_correction_revalidates(client, process, tmp_path):
    data = _wrong_total()
    inv = await _processed_invoice(client, process, tmp_path, data)
    assert "TOTAL_MISMATCH" in {i["code"] for i in inv["issues"]}
    r = await client.patch(f"/api/invoices/{inv['id']}",
                           json={"fields": {"total": data["correct_total"]}, "corrected_by": "alice"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == data["correct_total"]
    assert "TOTAL_MISMATCH" not in {i["code"] for i in body["issues"]}
    assert body["fields"]["total"]["confidence"] == 1.0
    assert body["fields"]["total"]["evidence"] == "manual correction"
    assert body["review_status"] == "corrected"
    log = (await client.get(f"/api/invoices/{inv['id']}/corrections")).json()
    assert [(c["field"], c["old_value"], c["new_value"], c["corrected_by"]) for c in log] == [
        ("total", data["total"], data["correct_total"], "alice")]


async def test_patch_approve_clears_review_when_no_errors(client, process, tmp_path):
    data = make_invoice(12)
    inv = await _processed_invoice(client, process, tmp_path, data)
    assert inv["needs_review"] is True  # heuristic provider → LOW_CONFIDENCE warnings
    body = (await client.patch(f"/api/invoices/{inv['id']}", json={"approve": True})).json()
    assert body["review_status"] == "approved" and body["needs_review"] is False


async def test_patch_approve_refused_while_errors_remain(client, process, tmp_path):
    inv = await _processed_invoice(client, process, tmp_path, _wrong_total(13))
    body = (await client.patch(f"/api/invoices/{inv['id']}", json={"approve": True})).json()
    assert body["review_status"] != "approved" and body["needs_review"] is True


async def test_patch_unknown_field_422(client, process, tmp_path):
    inv = await _processed_invoice(client, process, tmp_path, make_invoice(14))
    r = await client.patch(f"/api/invoices/{inv['id']}", json={"fields": {"iban": "DE00"}})
    assert r.status_code == 422


async def test_patch_invalid_number_422(client, process, tmp_path):
    inv = await _processed_invoice(client, process, tmp_path, make_invoice(15))
    r = await client.patch(f"/api/invoices/{inv['id']}", json={"fields": {"total": "twelve"}})
    assert r.status_code == 422
    r = await client.patch(f"/api/invoices/{inv['id']}", json={"fields": {"invoice_date": "31/31/2026"}})
    assert r.status_code == 422


async def test_patch_line_items_replaced_and_logged(client, process, tmp_path):
    data = make_invoice(16)
    inv = await _processed_invoice(client, process, tmp_path, data)
    items = [{"description": "Consolidated", "quantity": "1", "unit_price": data["subtotal"],
              "amount": data["subtotal"]}]
    body = (await client.patch(f"/api/invoices/{inv['id']}", json={"line_items": items})).json()
    assert [li["description"] for li in body["line_items"]] == ["Consolidated"]
    log = (await client.get(f"/api/invoices/{inv['id']}/corrections")).json()
    assert log[0]["field"] == "line_items"


async def test_review_queue_lists_flagged(client, process, tmp_path):
    flagged = await _processed_invoice(client, process, tmp_path, _wrong_total(17), "f.pdf")
    await client.patch(f"/api/invoices/{flagged['id']}", json={})
    other = await _processed_invoice(client, process, tmp_path, make_invoice(18), "o.pdf")
    await client.patch(f"/api/invoices/{other['id']}", json={"approve": True})
    queue = (await client.get("/api/invoices", params={"needs_review": True})).json()
    assert [i["id"] for i in queue["items"]] == [flagged["id"]]
    assert queue["items"][0]["filename"] == "f.pdf"
    assert (await client.get(f"/api/invoices/{flagged['id']}")).json()["id"] == flagged["id"]
    assert (await client.get("/api/invoices/00000000-0000-0000-0000-000000000000")).status_code == 404
