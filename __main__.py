import argparse
import sys
from pathlib import Path

from .engine import FORMATS, OCRError, languages, process


def main():
    ap = argparse.ArgumentParser(prog="ocrdrop", description="Offline OCR for images and PDFs.")
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--lang", default="eng", help="e.g. eng or eng+hin (default: eng)")
    ap.add_argument("--formats", default="txt,pdf,json", help="comma list of: txt,pdf,json")
    ap.add_argument("--out", type=Path, help="output folder (default: next to each input)")
    ap.add_argument("--no-clean", action="store_true", help="skip deskew/contrast clean-up")
    ap.add_argument("--print", action="store_true", help="print the recognised text")
    ap.add_argument("--langs", action="store_true", help="list installed OCR languages")
    a = ap.parse_args()
    if a.langs:
        print(", ".join(languages()) or "Tesseract not found")
        return
    if not a.files:
        ap.error("give at least one file")
    formats = tuple(f.strip() for f in a.formats.split(",") if f.strip())
    failed = 0
    for f in a.files:
        try:
            r = process(f, a.out, formats, a.lang, preprocess=not a.no_clean)
            print(f"OK   {f}: {r.words} words, confidence {r.confidence}%")
            for out in r.files:
                print(f"       -> {out}")
            if a.print:
                print(r.text)
        except (OCRError, OSError) as e:
            failed += 1
            print(f"FAIL {f}: {e}", file=sys.stderr)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
