"""Find external programs, including Windows installs that are not on PATH."""
import os
import shutil
import sys
from pathlib import Path

WINDOWS_PLACES = {
    "tesseract": [r"{ProgramFiles}\Tesseract-OCR", r"{ProgramFiles(x86)}\Tesseract-OCR",
                  r"{LOCALAPPDATA}\Programs\Tesseract-OCR"],
    "pdftoppm": [r"{LOCALAPPDATA}\Microsoft\WinGet\Links", r"{ProgramFiles}\poppler\Library\bin"],
}


def find(tool: str) -> str | None:
    exe = f"{tool}.exe" if os.name == "nt" else tool
    base = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
    for hit in (base / "engines").rglob(exe):  # optional bundled copies
        return str(hit)
    if found := shutil.which(tool):
        return found
    if os.name == "nt":
        for pattern in WINDOWS_PLACES.get(tool, []):
            folder = pattern
            for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
                folder = folder.replace("{" + var + "}", os.environ.get(var, ""))
            if (path := Path(folder, exe)).is_file():
                return str(path)
    return None
