# Build the Windows widget

Build once; give users `ocrdrop-setup.exe`. Users do not need Python.

## On a Windows PC
1. `winget install Python.Python.3.12`
2. `winget install JRSoftware.InnoSetup`
3. Open the project folder in a terminal and run `.\build.bat`
4. The installer is `Output\ocrdrop-setup.exe`

## On GitHub
Push the project. Open Actions > "Windows installer" and download the
`ocrdrop-setup` artifact when the run finishes.

## What users need to install first
OCR itself runs on Tesseract, and PDFs are read with Poppler:

    winget install UB-Mannheim.TesseractOCR
    winget install oschwartz10612.Poppler

Restart the widget afterwards. Extra languages: add them in the Tesseract
installer, then pick the language from the widget's right-click menu.

## Before releasing publicly
- Test on clean Windows 10 and 11 PCs.
- The installer is unsigned, so SmartScreen warns users until you buy a code-signing certificate.
- Qt (PySide6) is LGPL and Tesseract is Apache-2.0: include their licence notices.
