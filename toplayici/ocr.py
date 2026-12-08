"""Tesseract ile Türkçe OCR. Tesseract: winget install UB-Mannheim.TesseractOCR
Türkçe dil verisi proje içindeki tessdata/ klasöründen okunur (tessdata_fast/tur.traineddata)."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytesseract

KOK = Path(__file__).resolve().parent.parent
_ADAY = [shutil.which("tesseract"), r"C:\Program Files\Tesseract-OCR\tesseract.exe"]
_EXE = next((a for a in _ADAY if a and Path(a).exists()), None)
if not _EXE:
    raise ImportError("Tesseract bulunamadı")
pytesseract.pytesseract.tesseract_cmd = _EXE
if (KOK / "tessdata" / "tur.traineddata").exists():
    os.environ["TESSDATA_PREFIX"] = str(KOK / "tessdata")


def sayfa_oku(sayfa, dpi: int = 200) -> str:
    """pdfplumber sayfasını görüntüye çevirip Türkçe OCR uygular."""
    img = sayfa.to_image(resolution=dpi).original
    try:
        return pytesseract.image_to_string(img, lang="tur")
    except pytesseract.TesseractError as e:
        raise RuntimeError(str(e)) from e
