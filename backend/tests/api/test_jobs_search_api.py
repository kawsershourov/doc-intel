from tests.api.test_documents_api import _files
from tests.fixtures.factory import make_invoice, make_invoice_pdf


async def _upload(client, path):
    return (await client.post("/api/documents", files=_files(path))).json()["documents"][0]["id"]


async def test_reprocess_document_enqueues(client, process, tmp_path):
    doc_id = await _upload(client, make_invoice_pdf(tmp_path / "a.pdf", [make_invoice(1)]))
    await process(doc_id)
    client.queue.jobs.clear()
    r = await client.post(f"/api/documents/{doc_id}/reprocess")
    assert r.status_code == 202 and r.json()["status"] == "queued"
    assert client.queue.jobs == [("process_document", (doc_id,))]


async def test_reprocess_processing_conflict_409(client, tmp_path, db_session):
    from sqlalchemy import update

    from app.db.models import Document

    doc_id = await _upload(client, make_invoice_pdf(tmp_path / "b.pdf", [make_invoice(2)]))
    await db_session.execute(update(Document).values(status="processing"))
    await db_session.commit()
    assert (await client.post(f"/api/documents/{doc_id}/reprocess")).status_code == 409


async def test_reprocess_failed_recovers(client, process, tmp_path, db_session):
    from app.db.models import Document

    bad = tmp_path / "flaky.pdf"
    bad.write_bytes(b"%PDF-1.7\n" + b"\x13junk" * 40)
    doc_id = await _upload(client, bad)
    await process(doc_id)
    doc = await db_session.get(Document, __import__("uuid").UUID(doc_id))
    assert doc.status == "failed"
    # the underlying problem gets fixed (e.g. storage repaired) → reprocess all failed jobs
    make_invoice_pdf(tmp_path / "fixed.pdf", [make_invoice(3)])
    open(doc.stored_path, "wb").write((tmp_path / "fixed.pdf").read_bytes())
    client.queue.jobs.clear()
    r = await client.post("/api/jobs/reprocess-failed")
    assert r.json() == {"requeued": 1}
    assert client.queue.jobs == [("process_document", (doc_id,))]
    await process(doc_id)
    body = (await client.get(f"/api/documents/{doc_id}")).json()
    assert body["status"] == "completed" and body["attempts"] == 2 and body["error_code"] is None


async def test_search_endpoint_modes(client, process, tmp_path):
    data = make_invoice(4, supplier="Zephyr Logistics")
    doc_id = await _upload(client, make_invoice_pdf(tmp_path / "s.pdf", [data]))
    await process(doc_id)
    for mode in ("keyword", "semantic", "hybrid"):
        r = await client.get("/api/search", params={"q": "Zephyr logistics", "mode": mode})
        assert r.status_code == 200, r.text
        assert r.json()["items"][0]["invoice_number"] == data["invoice_number"], mode
    r = await client.get("/api/search", params={"currency": "USD"})
    assert r.status_code == 200 and len(r.json()["items"]) == 1
    assert (await client.get("/api/search")).status_code == 422
    assert (await client.get("/api/search", params={"q": "x", "mode": "bogus"})).status_code == 422


async def test_metrics_counts(client, process, tmp_path):
    ok = await _upload(client, make_invoice_pdf(tmp_path / "m1.pdf", [make_invoice(5), make_invoice(6)]))
    bad = tmp_path / "m2.pdf"
    bad.write_bytes(b"%PDF-1.7\n" + b"\x13junk" * 40)
    failed = await _upload(client, bad)
    queued = await _upload(client, make_invoice_pdf(tmp_path / "m3.pdf", [make_invoice(7)]))
    for d in (ok, failed):
        await process(d)
    m = (await client.get("/api/metrics")).json()
    assert m["documents"]["by_status"] == {"completed": 1, "failed": 1, "queued": 1}
    assert m["invoices"]["total"] == 2
    assert m["documents"]["success_rate"] == 0.5 and m["documents"]["failure_rate"] == 0.5
    assert "extract_text" in m["stage_avg_ms"]
    assert queued


async def test_reprocess_recovers_a_stale_processing_document(client, tmp_path, db_session):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.db.models import Document

    doc_id = await _upload(client, make_invoice_pdf(tmp_path / "c.pdf", [make_invoice(3)]))
    await db_session.execute(update(Document).values(status="processing",
                                                     updated_at=datetime.now(UTC) - timedelta(hours=2)))
    await db_session.commit()
    r = await client.post(f"/api/documents/{doc_id}/reprocess")
    assert r.status_code == 202 and r.json()["status"] == "queued"
    await db_session.execute(update(Document).values(status="processing",
                                                     updated_at=datetime.now(UTC) - timedelta(hours=2)))
    await db_session.commit()
    assert (await client.post("/api/jobs/reprocess-failed")).json() == {"requeued": 1}


async def test_reprocess_refuses_to_discard_corrections_unless_forced(client, process, tmp_path):
    doc_id = await _upload(client, make_invoice_pdf(tmp_path / "d.pdf", [make_invoice(4)]))
    await process(doc_id)
    inv = (await client.get(f"/api/documents/{doc_id}/results")).json()["invoices"][0]
    r = await client.patch(f"/api/invoices/{inv['id']}", json={"fields": {"customer_name": "Globex"}})
    assert r.status_code == 200, r.text
    r = await client.post(f"/api/documents/{doc_id}/reprocess")
    assert r.status_code == 409 and "correction" in r.json()["detail"].lower()
    assert (await client.get(f"/api/invoices/{inv['id']}/corrections")).json()  # audit trail still there
    r = await client.post(f"/api/documents/{doc_id}/reprocess", params={"force": "true"})
    assert r.status_code == 202
