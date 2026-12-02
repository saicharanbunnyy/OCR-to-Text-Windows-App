"""ocrdrop: offline OCR with image clean-up, confidence scores and searchable PDFs."""
from .engine import OCRError, Result, process

__all__ = ["OCRError", "Result", "process"]
