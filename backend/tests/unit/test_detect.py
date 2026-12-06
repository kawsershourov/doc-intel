import os
import zipfile

import pytest

from app.processing.detect import detect_file_type
from app.processing.types import FileType, ProcessingError
from tests.fixtures.factory import (
    SAMPLE_INVOICE,
    make_csv,
    make_invoice_image,
    make_invoice_pdf,
    make_tiff,
    make_xls,
    make_xlsx,
    register_rows,
)


def _build(kind: str, tmp_path):
    rows = register_rows([SAMPLE_INVOICE])
    builders = {
        "pdf": lambda p: make_invoice_pdf(p),
        "png": lambda p: make_invoice_image(p, fmt="PNG"),
        "jpg": lambda p: make_invoice_image(p, fmt="JPEG"),
        "tiff": lambda p: make_tiff(p, [SAMPLE_INVOICE]),
        "xlsx": lambda p: make_xlsx(p, {"Invoices": rows}),
        "xls": lambda p: make_xls(p, rows),
        "csv": lambda p: make_csv(p, rows),
    }
    path = tmp_path / f"doc.{kind}"
    builders[kind](path)
    return path


@pytest.mark.parametrize(
    "kind,expected",
    [("pdf", FileType.PDF), ("png", FileType.PNG), ("jpg", FileType.JPEG), ("tiff", FileType.TIFF),
     ("xlsx", FileType.XLSX), ("xls", FileType.XLS), ("csv", FileType.CSV)],
)
def test_detect_each_type(kind, expected, tmp_path):
    path = _build(kind, tmp_path)
    assert detect_file_type(path, path.name) == expected


def test_spoofed_extension(tmp_path):
    png = make_invoice_image(tmp_path / "real.png", fmt="PNG")
    spoofed = tmp_path / "x.pdf"
    png.rename(spoofed)
    assert detect_file_type(spoofed, "x.pdf") == FileType.PNG


def test_empty_file_raises(tmp_path):
    p = tmp_path / "empty.pdf"
    p.write_bytes(b"")
    with pytest.raises(ProcessingError) as e:
        detect_file_type(p, p.name)
    assert e.value.code == "EMPTY_FILE"


def test_unknown_binary_raises(tmp_path):
    p = tmp_path / "x.bin"
    p.write_bytes(os.urandom(4096).replace(b"\x00", b"\x01") + b"\x00")
    with pytest.raises(ProcessingError) as e:
        detect_file_type(p, p.name)
    assert e.value.code == "UNSUPPORTED_TYPE"


def test_zip_not_xlsx_raises(tmp_path):
    p = tmp_path / "fake.xlsx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(ProcessingError) as e:
        detect_file_type(p, p.name)
    assert e.value.code == "UNSUPPORTED_TYPE"


def test_binary_named_csv_rejected(tmp_path):
    p = tmp_path / "x.csv"
    p.write_bytes(b"a,b\x00\x00\x01binary")
    with pytest.raises(ProcessingError) as e:
        detect_file_type(p, p.name)
    assert e.value.code == "UNSUPPORTED_TYPE"
