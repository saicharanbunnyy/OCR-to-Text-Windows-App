"""Floating widget: drop a scan, PDF or photo on the bubble to OCR it.

Saves text / searchable PDF / JSON next to the original and copies the text
to the clipboard. Native Qt window; nothing leaves the computer.
"""
import sys
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QLockFile, QPoint, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFont, QIcon, QPainter, QPen,
                           QPixmap, QRegion)
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon, QWidget

from .engine import SUPPORTED, languages, process

SIZE, BUBBLE = 220, 92
BG, RING, HOT = QColor("#161a33"), QColor("#4b54a8"), QColor("#7cf0c8")
INK, DIM = QColor("#f1f3ff"), QColor("#a4abd6")
RUN_KEY = r"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run"
settings = lambda: QSettings("ocrdrop", "widget")


def icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(BG)
    p.setPen(QPen(HOT, 6))
    p.drawEllipse(6, 6, 52, 52)
    p.end()
    return QIcon(pm)


class Widget(QWidget):
    finished = Signal(str, str, bool)  # message, folder, failed

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setWindowTitle("ocrdrop")
        self.over, self.busy, self.status, self.folder, self.press = False, False, "", "", None
        self.finished.connect(self.done)
        screen = QApplication.primaryScreen().availableGeometry()
        self.center = settings().value("center", screen.bottomRight() - QPoint(SIZE // 2, SIZE // 2))
        self.setFixedSize(SIZE, SIZE)  # fixed: Windows cancels a drag if the target resizes
        self.place()

    def place(self):
        screen = (QApplication.screenAt(self.center) or QApplication.primaryScreen()).availableGeometry()
        h = SIZE // 2
        self.center = QPoint(max(screen.left() + h, min(self.center.x(), screen.right() - h)),
                             max(screen.top() + h, min(self.center.y(), screen.bottom() - h)))
        self.move(self.center.x() - h, self.center.y() - h)
        r = (SIZE if self.over else BUBBLE) // 2  # bigger drop target while dragging
        self.setMask(QRegion(h - r, h - r, 2 * r, 2 * r, QRegion.Ellipse))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = self.rect().center()
        r = SIZE // 2 - 6 if self.over else BUBBLE // 2 - 4
        p.setBrush(BG)
        p.setPen(QPen(HOT if self.over or self.status == "✓" else RING, 4))
        p.drawEllipse(c, r, r)
        font = QFont("Segoe UI")
        font.setBold(True)
        font.setPointSize(13 if not self.over else 15)
        p.setFont(font)
        p.setPen(INK)
        label = "…" if self.busy else self.status or ("Drop to\nread" if self.over else "OCR")
        p.drawText(self.rect(), Qt.AlignCenter, label)

    # ---------- drag and drop ----------
    @staticmethod
    def files(event):
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        return [p for p in paths if p.suffix.lower() in SUPPORTED and p.is_file()]

    def dragEnterEvent(self, e):
        if self.files(e) and not self.busy:
            e.setDropAction(Qt.CopyAction)
            e.accept()
            self.over = True
            self.place()

    def dragLeaveEvent(self, _):
        self.over = False
        self.place()

    def dropEvent(self, e):
        paths = self.files(e)
        e.setDropAction(Qt.CopyAction)
        e.accept()
        self.over = False
        self.place()
        if paths:
            self.start(paths)

    # ---------- mouse ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press = (e.globalPosition().toPoint(), self.center, False)

    def mouseMoveEvent(self, e):
        if self.press:
            start, center, moved = self.press
            delta = e.globalPosition().toPoint() - start
            if moved or delta.manhattanLength() > 6:
                self.press = (start, center, True)
                self.center = center + delta
                self.place()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self.press:
            return
        moved, self.press = self.press[2], None
        if moved:
            settings().setValue("center", self.center)
        elif not self.busy:
            names, _ = QFileDialog.getOpenFileNames(
                self, "Choose scans or PDFs", "",
                "Scans (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp *.pdf)")
            if names:
                self.start([Path(n) for n in names])

    def contextMenuEvent(self, _):
        self.menu().exec(QCursor.pos())

    # ---------- settings menu ----------
    def menu(self):
        s, menu = settings(), QMenu(self)

        def toggle(menu, key, text, default=True):
            a = menu.addAction(text)
            a.setCheckable(True)
            a.setChecked(s.value(key, default, bool))
            a.toggled.connect(lambda on: s.setValue(key, on))

        out = menu.addMenu("Save")
        toggle(out, "txt", "Text file (.txt)")
        toggle(out, "pdf", "Searchable PDF (.ocr.pdf)")
        toggle(out, "json", "Word confidences (.ocr.json)", False)
        toggle(menu, "clipboard", "Copy text to clipboard")
        toggle(menu, "clean", "Straighten and clean image first")
        langs = menu.addMenu(f"Language: {s.value('lang', 'eng')}")
        for code in languages():
            langs.addAction(code, lambda code=code: s.setValue("lang", code))
        menu.addSeparator()
        menu.addAction("Choose files…", lambda: self.mouseReleaseEvent_pick())
        if self.folder:
            menu.addAction("Open output folder",
                           lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.folder)))
        menu.addAction("Show widget", lambda: (self.show(), self.raise_()))
        menu.addAction("Hide widget", self.hide)
        if sys.platform == "win32" and getattr(sys, "frozen", False):
            run = QSettings(RUN_KEY, QSettings.NativeFormat)
            a = menu.addAction("Start with Windows")
            a.setCheckable(True)
            a.setChecked(run.contains("ocrdrop"))
            a.toggled.connect(lambda on: run.setValue("ocrdrop", f'"{sys.executable}"')
                              if on else run.remove("ocrdrop"))
        menu.addSeparator()
        menu.addAction("Quit", QApplication.quit)
        return menu

    def mouseReleaseEvent_pick(self):
        names, _ = QFileDialog.getOpenFileNames(self, "Choose scans or PDFs")
        if names:
            self.start([Path(n) for n in names])

    # ---------- OCR ----------
    def start(self, paths):
        s = settings()
        formats = tuple(f for f in ("txt", "pdf", "json") if s.value(f, f != "json", bool))
        lang, clean = s.value("lang", "eng"), s.value("clean", True, bool)
        want_clip = s.value("clipboard", True, bool)
        self.busy, self.status = True, ""
        self.update()

        def work():  # off the UI thread so the widget stays responsive
            texts, notes, folder, failed = [], [], "", False
            for path in paths:
                try:
                    r = process(path, formats=formats, lang=lang, preprocess=clean)
                    texts.append(r.text)
                    notes.append(f"{path.name}: {r.words} words, {r.confidence}% confident"
                                 if r.words else f"{path.name}: no text found")
                    if r.files:
                        folder = str(r.files[0].parent)
                except Exception as e:  # always report back, or the widget stays busy
                    failed = True
                    notes.append(f"{path.name}: {e}")
            if want_clip and any(texts):
                self.clip = "\n\n".join(t for t in texts if t)
            self.finished.emit("\n".join(notes), folder, failed)

        threading.Thread(target=work, daemon=True).start()

    def done(self, message, folder, failed):
        self.busy, self.status = False, "!" if failed else "✓"
        self.folder = folder or self.folder
        clip = getattr(self, "clip", None)
        if clip:
            QApplication.clipboard().setText(clip)
            self.clip = None
            message += "\nText copied to clipboard."
        self.setToolTip(message)
        if getattr(self, "tray", None):
            self.tray.showMessage("ocrdrop", message[:250])
        self.update()
        QTimer.singleShot(4000, self.clear)

    def clear(self):
        self.status = ""
        self.update()


def smoke_test():
    """Used by the build to prove the packaged app starts and the engine imports."""
    import numpy  # noqa: F401
    Widget().grab()


def main():
    app = QApplication(sys.argv)
    if "--smoke-test" in sys.argv:
        return smoke_test()
    lock = QLockFile(str(Path(tempfile.gettempdir(), "ocrdrop-widget.lock")))
    if not lock.tryLock(100):
        return  # already running
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(icon())
    widget = Widget()
    widget.tray = QSystemTrayIcon(icon(), app)
    widget.tray.setToolTip("ocrdrop")
    widget.tray.setContextMenu(widget.menu())
    widget.finished.connect(lambda *_: widget.tray.setContextMenu(widget.menu()))
    widget.tray.activated.connect(lambda r: widget.show() if r == QSystemTrayIcon.Trigger else None)
    widget.tray.show()
    widget.show()
    app.exec()


if __name__ == "__main__":
    main()
