import json
import shutil
import subprocess

import pytest
from PIL import Image, ImageDraw, ImageFont

from ocrdrop import OCRError, process
from ocrdrop.engine import check_lang, clean, estimate_skew, free_name

needs = pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract missing")


def scan(path, angle=0):
    img = Image.new("L", (1000, 300), 255)
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=60)
    d.text((40, 40), "Invoice 4821 Total 950", fill=0, font=font)
    d.text((40, 150), "Paid in full thank you", fill=0, font=font)
    img.rotate(angle, expand=True, fillcolor=255).save(path)
    return path


def test_skew_is_estimated_and_removed(tmp_path):
    tilted = Image.open(scan(tmp_path / "t.png", angle=4))
    assert 3 <= abs(estimate_skew(tilted)) <= 5
    assert abs(estimate_skew(clean(tilted))) <= 1
    assert estimate_skew(Image.new("L", (500, 500), 255)) == 0  # blank page


def test_bad_language_and_files_rejected(tmp_path):
    for lang in ("eng; rm -rf /", "--oem", "", "eng+"):
        with pytest.raises(OCRError):
            check_lang(lang)
    (tmp_path / "x.exe").write_bytes(b"x")
    with pytest.raises(OCRError):
        process(tmp_path / "x.exe")
    with pytest.raises(OCRError):
        process(tmp_path / "missing.png")


def test_never_overwrites(tmp_path):
    (tmp_path / "a.txt").write_text("keep")
    assert free_name(tmp_path / "a", ".txt").name == "a (1).txt"


@needs
def test_outputs(tmp_path):
    r = process(scan(tmp_path / "s.png", angle=3))
    assert "INVOICE 4821" in r.text.upper() and r.confidence > 70
    names = sorted(f.name for f in r.files)
    assert names == ["s.ocr.json", "s.ocr.pdf", "s.txt"]
    data = json.loads((tmp_path / "s.ocr.json").read_text())
    assert data["pages"][0]["words"][0]["conf"] > 0
    pdf_text = subprocess.run(["pdftotext", str(tmp_path / "s.ocr.pdf"), "-"],
                              capture_output=True, text=True).stdout
    assert "Invoice" in pdf_text
    again = process(tmp_path / "s.png", formats=("txt",))  # second run must not overwrite
    assert again.files[0].name == "s (1).txt" and (tmp_path / "s.txt").exists()


@needs
@pytest.mark.skipif(not shutil.which("pdftoppm"), reason="poppler missing")
def test_scanned_pdf_and_outdir(tmp_path):
    Image.open(scan(tmp_path / "s.png")).convert("RGB").save(tmp_path / "s.pdf")
    r = process(tmp_path / "s.pdf", outdir=tmp_path / "out", formats=("txt",))
    assert "Paid in full".lower() in r.text.lower()
    assert (tmp_path / "out" / "s.txt").exists()


@needs
def test_blank_page_is_not_a_crash(tmp_path):
    Image.new("RGB", (400, 400), "white").save(tmp_path / "b.png")
    r = process(tmp_path / "b.png")
    assert r.text == "" and r.confidence == 0.0
