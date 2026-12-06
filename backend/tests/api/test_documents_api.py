from pathlib import Path

from tests.fixtures.factory import (
    SAMPLE_INVOICE,
    make_invoice,
    make_invoice_image,
    make_invoice_pdf,
    make_xlsx,
    register_rows,
)


def _files(*paths: Path, names: list[str] | None = None):
    names = names or [p.name for p in paths]
    return [("files", (n, p.read_bytes(), "application/octet-stream")) for p, n in zip(paths, names)]


async def test_requires_api_key(client):
    r = await client.get("/api/documents", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401
    r = await client.get("/api/documents", headers={"X-API-Key": ""})
    assert r.status_code == 401
    r = await client.get("/api/health", headers={"X-API-Key": ""})
    assert r.status_code == 200 and r.json()["status"] == "ok"


async def test_upload_multiple_files_accepted(client, tmp_path):
    pdf = make_invoice_pdf(tmp_path / "a.pdf", [make_invoice(1)])
    png = make_invoice_image(tmp_path / "b.png", fmt="PNG")
    xlsx = make_xlsx(tmp_path / "c.xlsx", {"S": register_rows([SAMPLE_INVOICE])})
    r = await client.post("/api/documents", files=_files(pdf, png, xlsx))
    assert r.status_code == 202, r.text
    body = r.json()
    assert len(body["documents"]) == 3 and body["rejected"] == []
    assert {d["status"] for d in body["documents"]} == {"queued"}
    assert [d["file_type"] for d in body["documents"]] == ["pdf", "png", "xlsx"]
    assert len(client.queue.jobs) == 3 and client.queue.jobs[0][0] == "process_document"


async def test_upload_rejects_unsupported(client, tmp_path):
    exe = tmp_path / "setup.exe"
    exe.write_bytes(b"MZ\x90\x00" + b"\x00" * 200)
    r = await client.post("/api/documents", files=_files(exe))
    assert r.status_code == 422
    assert r.json()["rejected"][0]["code"] == "UNSUPPORTED_TYPE"
    assert client.queue.jobs == []


async def test_upload_mixed_valid_and_invalid(client, tmp_path):
    pdf = make_invoice_pdf(tmp_path / "ok.pdf", [make_invoice(1)])
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    r = await client.post("/api/documents", files=_files(pdf, empty))
    assert r.status_code == 202
    assert len(r.json()["documents"]) == 1
    assert r.json()["rejected"][0]["code"] == "EMPTY_FILE"


async def test_upload_too_large_rejected(client, tmp_path, settings):
    settings.max_upload_mb = 0.001
    pdf = make_invoice_pdf(tmp_path / "big.pdf", [make_invoice(i) for i in range(3)])
    r = await client.post("/api/documents", files=_files(pdf))
    assert r.status_code == 422
    assert r.json()["rejected"][0]["code"] == "TOO_LARGE"
    assert list((settings.storage_dir).glob("*")) == []


async def test_upload_too_many_files(client, tmp_path, settings):
    settings.max_files_per_request = 2
    pdf = make_invoice_pdf(tmp_path / "x.pdf", [make_invoice(1)])
    r = await client.post("/api/documents", files=_files(pdf, pdf, pdf, names=["1.pdf", "2.pdf", "3.pdf"]))
    assert r.status_code == 400


async def test_upload_same_file_twice(client, tmp_path, process):
    pdf = make_invoice_pdf(tmp_path / "dup.pdf", [make_invoice(3)])
    ids = []
    for _ in range(2):
        r = await client.post("/api/documents", files=_files(pdf))
        assert r.status_code == 202
        ids.append(r.json()["documents"][0]["id"])
    for i in ids:
        await process(i)
    res = (await client.get(f"/api/documents/{ids[1]}/results")).json()
    codes = {iss["code"] for iss in res["invoices"][0]["issues"]}
    assert {"DUPLICATE_FILE", "DUPLICATE_INVOICE"} <= codes


async def test_get_document_status_and_progress(client, tmp_path, process):
    pdf = make_invoice_pdf(tmp_path / "s.pdf", [make_invoice(1), make_invoice(2)])
    doc_id = (await client.post("/api/documents", files=_files(pdf))).json()["documents"][0]["id"]
    r = await client.get(f"/api/documents/{doc_id}")
    assert r.json()["status"] == "queued" and r.json()["progress"] == 0.0
    await process(doc_id)
    body = (await client.get(f"/api/documents/{doc_id}")).json()
    assert body["status"] == "completed" and body["progress"] == 1.0 and body["page_count"] == 2
    assert {e["stage"] for e in body["events"]} >= {"detect", "extract_text", "index"}
    assert (await client.get("/api/documents/00000000-0000-0000-0000-000000000000")).status_code == 404


async def test_get_results_after_pipeline(client, tmp_path, process):
    data = make_invoice(4)
    pdf = make_invoice_pdf(tmp_path / "r.pdf", [data])
    doc_id = (await client.post("/api/documents", files=_files(pdf))).json()["documents"][0]["id"]
    await process(doc_id)
    body = (await client.get(f"/api/documents/{doc_id}/results")).json()
    [inv] = body["invoices"]
    assert inv["invoice_number"] == data["invoice_number"]
    assert inv["total"] == data["total"]
    assert inv["fields"]["total"]["confidence"] > 0
    assert len(inv["line_items"]) == len(data["line_items"])
    assert isinstance(inv["issues"], list)
    assert body["document"]["id"] == doc_id


async def test_list_documents_filters(client, tmp_path, process):
    ok = make_invoice_pdf(tmp_path / "good.pdf", [make_invoice(5)])
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"%PDF-1.7\n" + b"\x13junk" * 40)
    ids = [(await client.post("/api/documents", files=_files(p))).json()["documents"][0]["id"] for p in (ok, bad)]
    for i in ids:
        await process(i)
    failed = (await client.get("/api/documents", params={"status": "failed"})).json()
    assert [d["filename"] for d in failed["items"]] == ["broken.pdf"] and failed["total"] == 1
    assert failed["items"][0]["error_code"] == "CORRUPT_FILE"
    by_name = (await client.get("/api/documents", params={"q": "good"})).json()
    assert [d["filename"] for d in by_name["items"]] == ["good.pdf"]
    assert by_name["items"][0]["invoice_count"] == 1
    paged = (await client.get("/api/documents", params={"page_size": 1, "page": 2})).json()
    assert len(paged["items"]) == 1 and paged["total"] == 2


async def test_path_traversal_filename_sanitized(client, tmp_path, settings):
    csv = tmp_path / "x.csv"
    csv.write_text("Invoice No,Supplier,Total\nINV-1,Acme,10.00\n")
    r = await client.post("/api/documents", files=_files(csv, names=["../../etc/passwd.csv"]))
    doc = r.json()["documents"][0]
    assert doc["filename"] == "passwd.csv"
    stored = list(settings.storage_dir.glob("*"))
    assert len(stored) == 1 and stored[0].resolve().parent == settings.storage_dir.resolve()


async def test_download_original_file(client, tmp_path):
    pdf = make_invoice_pdf(tmp_path / "dl.pdf", [make_invoice(6)])
    doc_id = (await client.post("/api/documents", files=_files(pdf))).json()["documents"][0]["id"]
    r = await client.get(f"/api/documents/{doc_id}/file")
    assert r.status_code == 200 and r.content == pdf.read_bytes()
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_upload_rate_limited(client, tmp_path):
    from app.security import UPLOAD_LIMIT

    limit = int(UPLOAD_LIMIT.split("/")[0])
    f = tmp_path / "r.csv"
    f.write_text("invoice_number,total\nA1,1.00\n")
    codes = [(await client.post("/api/documents", files=_files(f))).status_code for _ in range(limit + 1)]
    assert codes[:limit] == [202] * limit
    assert codes[-1] == 429
