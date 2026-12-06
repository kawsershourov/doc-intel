"""OCR with image preprocessing (Tesseract via pytesseract, OpenCV for cleanup)."""

from __future__ import annotations

import io
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import cv2
import numpy as np
import pytesseract
from PIL import Image

from app.processing.types import ProcessingError

Image.MAX_IMAGE_PIXELS = 200_000_000  # decompression-bomb guard
# Tesseract spawns OpenMP threads per call; we parallelise across processes instead.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

_TESS_CONFIG = "--oem 1 --psm 6"
_NOISE_SIGMA_THRESHOLD = 12.0


def _noise_sigma(gray: np.ndarray) -> float:
    """Fast noise estimate (Immerkaer): sigma of the Laplacian residual."""
    kernel = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float32)
    conv = cv2.filter2D(gray.astype(np.float32), -1, kernel)
    h, w = gray.shape
    return float(np.sum(np.abs(conv)) * np.sqrt(0.5 * np.pi) / (6 * (w - 2) * (h - 2)))


def _deskew(gray: np.ndarray) -> np.ndarray:
    _, inv = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    inv = cv2.morphologyEx(inv, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    coords = np.column_stack(np.where(inv > 0))
    if len(coords) < 50:
        return gray
    angle = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))[-1]
    if angle > 45:
        angle -= 90
    if abs(angle) > 15 or abs(angle) <= 0.3:
        return gray
    h, w = gray.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)


def preprocess(img: Image.Image) -> np.ndarray:
    """Grayscale → upscale small images → denoise (if noisy) → deskew → adaptive binarisation."""
    gray = np.asarray(img.convert("L"))
    if gray.shape[1] < 1000:
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    if _noise_sigma(gray) > _NOISE_SIGMA_THRESHOLD:
        gray = cv2.fastNlMeansDenoising(gray, None, h=30, templateWindowSize=7, searchWindowSize=21)
    gray = _deskew(gray)
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 75, 10)


def ocr_image(img: Image.Image) -> tuple[str, float]:
    """Return (text, mean word confidence in 0..1)."""
    try:
        arr = preprocess(img)
        data = pytesseract.image_to_data(arr, config=_TESS_CONFIG, output_type=pytesseract.Output.DICT)
    except (pytesseract.TesseractError, OSError, cv2.error) as exc:
        raise ProcessingError("OCR_FAILED", str(exc)[:300]) from exc

    lines: dict[tuple[int, int, int], list[str]] = defaultdict(list)
    confs: list[float] = []
    for i, word in enumerate(data["text"]):
        conf = float(data["conf"][i])
        if not word.strip() or conf < 0:
            continue
        lines[(data["block_num"][i], data["par_num"][i], data["line_num"][i])].append(word)
        confs.append(conf)
    text = "\n".join(" ".join(ws) for _, ws in sorted(lines.items()))
    return text, (sum(confs) / len(confs) / 100.0) if confs else 0.0


def _ocr_png_bytes(data: bytes) -> tuple[str, float]:
    return ocr_image(Image.open(io.BytesIO(data)))


@lru_cache(maxsize=4)
def _pool(workers: int) -> ProcessPoolExecutor:
    return ProcessPoolExecutor(max_workers=workers)


def ocr_many(images: list[Image.Image], workers: int | None = None) -> list[tuple[str, float]]:
    """OCR many images in parallel processes, preserving order."""
    if not images:
        return []
    workers = workers or min(8, os.cpu_count() or 1)
    if workers == 1 or len(images) == 1:
        return [ocr_image(im) for im in images]
    payloads = []
    for im in images:
        buf = io.BytesIO()
        im.save(buf, "PNG")
        payloads.append(buf.getvalue())
    return list(_pool(workers).map(_ocr_png_bytes, payloads))
