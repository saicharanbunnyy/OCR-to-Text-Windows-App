"""Measure how much the clean-up step helps. Synthetic degraded scans with known text.

    python tools/benchmark.py            # 40 samples, writes docs/benchmark.md
"""
import random
import statistics
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ocrdrop.engine import clean, read_words  # noqa: E402

SENTENCES = [
    "Invoice 4821 was issued on 14 March 2026",
    "Total amount due is 1,950.00 rupees only",
    "Please remit payment within thirty days",
    "The quick brown fox jumps over the lazy dog",
    "Machine learning models need clean training data",
    "Meeting notes: review the quarterly results",
    "Patient name and date of birth are required",
    "Delivery address: 22 Park Street, Kolkata",
    "Terms and conditions apply to all purchases",
    "Contact support at help@example.com for assistance",
]


def make_sample(rng):
    lines = rng.sample(SENTENCES, 3)
    font = ImageFont.load_default(size=40)
    img = Image.new("L", (1250, 230), 255)
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((40, 20 + i * 66), line, fill=0, font=font)
    img = img.rotate(rng.uniform(-6, 6), resample=Image.BICUBIC, expand=True, fillcolor=255)
    a = np.asarray(img, dtype=float)
    a = 255 - (255 - a) * rng.uniform(0.25, 0.45)                # faded ink
    a += np.random.default_rng(rng.randrange(10**6)).normal(0, rng.uniform(18, 34), a.shape)
    img = Image.fromarray(np.clip(a, 0, 255).astype("uint8")).filter(
        ImageFilter.GaussianBlur(rng.uniform(1.0, 1.8)))
    img = img.resize((img.width // 2, img.height // 2), Image.BILINEAR)  # low resolution
    return img, " ".join(lines)


def cer(ref, hyp):
    ref, hyp = " ".join(ref.split()), " ".join(hyp.split())
    prev = list(range(len(hyp) + 1))
    for i, rc in enumerate(ref, 1):
        cur = [i]
        for j, hc in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc)))
        prev = cur
    return prev[-1] / max(len(ref), 1)


def main(n=40):
    rng = random.Random(7)
    raw, cleaned, conf_raw, conf_clean = [], [], [], []
    for k in range(n):
        img, truth = make_sample(rng)
        if k == 0:
            img.save(Path(__file__).resolve().parents[1] / "docs" / "sample_degraded.png")
        for fn, errs, confs in ((lambda i: i.convert("L"), raw, conf_raw), (clean, cleaned, conf_clean)):
            words, text = read_words(fn(img), "eng")
            errs.append(cer(truth, text))
            confs.append(sum(w.conf for w in words) / len(words) if words else 0)
    pct = lambda x: f"{100 * x:.1f}%"
    rows = [
        ("Character error rate, mean (lower is better)", pct(statistics.mean(raw)), pct(statistics.mean(cleaned))),
        ("Character error rate, median", pct(statistics.median(raw)), pct(statistics.median(cleaned))),
        ("Samples read perfectly", f"{sum(e == 0 for e in raw)}/{n}", f"{sum(e == 0 for e in cleaned)}/{n}"),
        ("Mean word confidence", f"{statistics.mean(conf_raw):.1f}", f"{statistics.mean(conf_clean):.1f}"),
    ]
    out = ["| Metric | Tesseract alone | ocrdrop clean-up + Tesseract |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    table = "\n".join(out)
    print(table)
    Path(__file__).resolve().parents[1].joinpath("docs", "benchmark.md").write_text(
        f"{n} synthetic degraded scans (rotated up to 6 degrees, faded, noisy, blurred, "
        f"low resolution), Tesseract English model.\n\n{table}\n", "utf-8")


if __name__ == "__main__":
    main()
