"""OCR pipeline: load pages -> clean up -> Tesseract -> text, confidences, searchable PDF."""
import csv
import io
import json
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, ImageSequence

from .engines import find

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
SUPPORTED = IMAGE_EXT | {".pdf"}
FORMATS = ("txt", "pdf", "json")
SUFFIX = {"txt": ".txt", "pdf": ".ocr.pdf", "json": ".ocr.json"}
MAX_PAGES = 200


class OCRError(Exception):
    pass


@dataclass
class Word:
    text: str
    conf: float
    box: tuple  # left, top, width, height in pixels of the cleaned-up page


@dataclass
class Result:
    source: Path
    text: str = ""
    confidence: float = 0.0  # mean word confidence, 0-100
    pages: list = field(default_factory=list)  # list[list[Word]]
    files: list = field(default_factory=list)

    @property
    def words(self):
        return sum(len(p) for p in self.pages)


def run(args, binary=False):
    exe = find(args[0])
    if not exe:
        raise OCRError(f"{args[0]} is not installed (see README)")
    p = subprocess.run([exe, *args[1:]], capture_output=True, timeout=900,
                       stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode:
        tail = p.stderr.decode(errors="replace").strip().splitlines()[-3:]
        raise OCRError(f"{args[0]}: " + " | ".join(tail))
    return p.stdout


def languages() -> list[str]:
    try:
        out = run(["tesseract", "--list-langs"]).decode(errors="replace").splitlines()
    except OCRError:
        return []
    return sorted(x.strip() for x in out[1:] if x.strip() and x.strip() != "osd")


# ---------- loading ----------
def load_pages(path: Path, dpi=300) -> list[Image.Image]:
    if path.suffix.lower() == ".pdf":
        with tempfile.TemporaryDirectory() as tmp:
            run(["pdftoppm", "-png", "-r", str(dpi), "-l", str(MAX_PAGES), str(path),
                 str(Path(tmp, "p"))])
            return [Image.open(f).convert("RGB") for f in sorted(Path(tmp).glob("p*.png"))]
    with Image.open(path) as im:
        frames = [ImageOps.exif_transpose(f.copy()) if im.n_frames == 1 else f.copy()
                  for f in ImageSequence.Iterator(im)][:MAX_PAGES]
        rgba = [f.convert("RGBA") for f in frames]
    pages = []
    for f in rgba:  # flatten transparency onto white
        flat = Image.new("RGB", f.size, "white")
        flat.paste(f, mask=f.getchannel("A"))
        pages.append(flat)
    return pages


# ---------- clean-up ----------
def estimate_skew(gray: Image.Image) -> float:
    """Angle (degrees) to rotate the page by so text lines become horizontal."""
    small = gray.copy()
    small.thumbnail((700, 700))
    ink = Image.fromarray(((np.asarray(small) < 128) * 255).astype("uint8"))

    def score(angle):
        rows = np.asarray(ink.rotate(angle, resample=Image.NEAREST)).sum(axis=1, dtype=float)
        return rows.var()

    best, best_score = 0.0, score(0.0)
    for angle in np.arange(-8, 8.01, 0.5):
        if (s := score(angle)) > best_score * 1.001:
            best, best_score = float(angle), s
    for angle in np.arange(best - 0.4, best + 0.41, 0.1):  # refine
        if (s := score(angle)) > best_score:
            best, best_score = float(angle), s
    return round(best, 1)


def clean(img: Image.Image) -> Image.Image:
    gray = ImageOps.grayscale(img)
    if min(gray.size) < 1000:  # small text OCRs better when enlarged
        scale = min(3.0, 1000 / min(gray.size))
        gray = gray.resize((round(gray.width * scale), round(gray.height * scale)), Image.LANCZOS)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    angle = estimate_skew(gray)
    if abs(angle) >= 0.3:
        gray = gray.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=255)
    return gray


# ---------- Tesseract ----------
def check_lang(lang: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+(\+[A-Za-z0-9_]+)*", lang or ""):
        raise OCRError(f"Invalid language '{lang}'. Use codes like eng or eng+hin")
    return lang


def read_words(img: Image.Image, lang: str):
    """Return (words, text) for one page using Tesseract's TSV output."""
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp, "page.png")
        img.save(png)
        tsv = run(["tesseract", str(png), "stdout", "-l", lang, "tsv"]).decode("utf-8", "replace")
    rows = csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
    words, lines, last = [], [], None
    for r in rows:
        if r.get("level") != "5" or not (r.get("text") or "").strip() or float(r["conf"]) < 0:
            continue
        words.append(Word(r["text"].strip(), float(r["conf"]),
                          tuple(int(r[k]) for k in ("left", "top", "width", "height"))))
        key = (r["block_num"], r["par_num"], r["line_num"])
        if key != last:
            if last and key[:2] != last[:2]:
                lines.append("")  # blank line between paragraphs
            lines.append([])
            last = key
        lines[-1].append(r["text"].strip())
    return words, "\n".join(" ".join(l) if l else "" for l in lines)


def free_name(base: Path, suffix: str) -> Path:
    n = 0
    while True:
        dest = base.with_name(f"{base.stem}{f' ({n})' if n else ''}{suffix}")
        if not dest.exists():
            return dest
        n += 1


def process(path, outdir=None, formats=("txt", "pdf", "json"), lang="eng",
            preprocess=True, save=True) -> Result:
    """OCR one image or PDF. Files go next to the source unless outdir is given.
    Existing files are never overwritten."""
    path, lang = Path(path), check_lang(lang)
    if path.suffix.lower() not in SUPPORTED or not path.is_file():
        raise OCRError(f"Unsupported or missing file: {path.name}")
    if bad := [f for f in formats if f not in FORMATS]:
        raise OCRError(f"Unknown output format: {bad[0]}")
    try:
        pages = load_pages(path)
    except OCRError:
        raise
    except Exception as e:
        raise OCRError(f"Cannot read {path.name}: {e}") from e
    if not pages:
        raise OCRError("No pages found")
    images = [clean(p) if preprocess else ImageOps.grayscale(p) for p in pages]

    result = Result(source=path)
    texts = []
    for img in images:
        words, text = read_words(img, lang)
        result.pages.append(words)
        texts.append(text)
    result.text = "\n\n".join(t for t in texts if t)
    allwords = [w for p in result.pages for w in p]
    result.confidence = round(sum(w.conf for w in allwords) / len(allwords), 1) if allwords else 0.0
    if not save:
        return result

    folder = Path(outdir) if outdir else path.parent
    folder.mkdir(parents=True, exist_ok=True)
    base = folder / path.stem
    if "txt" in formats:
        out = free_name(base, SUFFIX["txt"])
        out.write_text(result.text, "utf-8")
        result.files.append(out)
    if "json" in formats:
        out = free_name(base, SUFFIX["json"])
        out.write_text(json.dumps({
            "file": path.name, "language": lang, "mean_confidence": result.confidence,
            "pages": [{"page": i + 1, "words": [{"text": w.text, "conf": w.conf, "box": list(w.box)}
                                                 for w in p]} for i, p in enumerate(result.pages)],
        }, indent=2, ensure_ascii=False), "utf-8")
        result.files.append(out)
    if "pdf" in formats:
        out = free_name(base, SUFFIX["pdf"])
        with tempfile.TemporaryDirectory() as tmp:
            names = []
            for i, img in enumerate(images):
                p = Path(tmp, f"{i:04d}.png")
                img.save(p)
                names.append(str(p))
            listing = Path(tmp, "pages.txt")
            listing.write_text("\n".join(names), "utf-8")
            run(["tesseract", str(listing), str(Path(tmp, "result")), "-l", lang, "pdf"])
            Path(tmp, "result.pdf").replace(out) if Path(tmp).drive == out.drive else \
                out.write_bytes(Path(tmp, "result.pdf").read_bytes())
        result.files.append(out)
    return result
