<p align="center"><img src="docs/banner.png" alt="ocrdrop: drop a scan, get the text"></p>

# ocrdrop

A floating Windows widget for **offline OCR**. Drop a scan, photo or PDF on the
bubble. ocrdrop straightens and cleans the image, reads it with Tesseract, then:

- copies the text to your clipboard
- saves `name.txt` next to the original
- saves `name.ocr.pdf`, a PDF you can search and copy text from
- optionally saves `name.ocr.json`, with the confidence score of every word

Nothing is uploaded. Existing files are never overwritten.

![Input scan and recognised text](docs/demo.png)

## Why the clean-up step matters
Scans are often tilted, faded and noisy. ocrdrop estimates the tilt, rotates the
page upright, boosts contrast and enlarges small text before OCR. Measured on
40 synthetic degraded scans (rotated up to 6 degrees, faded, noisy, blurred, low
resolution) with the English Tesseract model:

| Metric | Tesseract alone | ocrdrop clean-up + Tesseract |
|---|---|---|
| Character error rate, mean (lower is better) | 14.4% | 0.3% |
| Character error rate, median | 0.0% | 0.0% |
| Samples read perfectly | 22/40 | 37/40 |
| Mean word confidence | 91.8 | 94.9 |

Reproduce with `python tools/benchmark.py`. These are **synthetic** scans with
known text, a controlled test and not a claim about every real-world document.

## How it works
```
image / PDF -> load pages -> grayscale -> upscale small text -> contrast
            -> deskew (projection-profile search, +-8 degrees)
            -> Tesseract (word boxes + confidences) -> text / searchable PDF / JSON
```

## Install
Windows: see [WINDOWS.md](WINDOWS.md) to build the installer.
From source (Python 3.11+):

    pip install ".[desktop]"
    python run_desktop.py                # the widget
    ocrdrop scan.png --print             # command line
    ocrdrop scan.pdf --lang eng+hin --formats txt,pdf
    ocrdrop --langs

Needs [Tesseract](https://github.com/tesseract-ocr/tesseract) (and Poppler for PDFs).

## Widget
Drag it to move it. Click it to choose files. Right-click for outputs,
language, clipboard, "Start with Windows" and Quit.

## Limits
- Best on printed text. Handwriting, tables and complex layouts are weak spots.
- Accuracy depends on scan quality; 300 dpi, evenly lit pages work best.
- The searchable PDF embeds the cleaned, grayscale page images.
- Windows widget and installer are not yet tested on real Windows machines.

## Ideas
Field extraction (invoices to CSV), a handwriting model, a table detector,
side-by-side confidence highlighting.
