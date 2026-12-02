import os
import shutil
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ocrdrop.desktop import Widget  # noqa: E402


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract missing")
def test_drop_runs_ocr_and_fills_clipboard(tmp_path):
    app = QApplication.instance() or QApplication([])
    img = Image.new("L", (900, 200), 255)
    ImageDraw.Draw(img).text((30, 50), "Receipt 7731 paid", fill=0, font=ImageFont.load_default(size=60))
    src = tmp_path / "r.png"
    img.save(src)
    w = Widget()
    w.show()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(src))])
    args = (Qt.CopyAction | Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
    app.sendEvent(w, QDragEnterEvent(QPoint(110, 110), *args))
    assert w.over
    got = []
    w.finished.connect(lambda m, f, failed: got.append((m, failed)))
    app.sendEvent(w, QDropEvent(QPoint(110, 110).toPointF(), *args))
    for _ in range(1000):
        app.processEvents()
        if got:
            break
        time.sleep(0.01)
    assert got and not got[0][1], got
    assert "7731" in QApplication.clipboard().text()
    assert (tmp_path / "r.txt").exists() and (tmp_path / "r.ocr.pdf").exists()
    assert not w.busy and not w.over
