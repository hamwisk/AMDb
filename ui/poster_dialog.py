import sqlite3
from collections import deque
from pathlib import Path
from urllib.parse import urlencode

from PyQt5.QtCore import QBuffer, QIODevice, QThread, Qt, QUrl
from PyQt5.QtGui import QDesktopServices, QImage, QPixmap
from PyQt5.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout
)

from config.logger import log_error
from db.database_operations import replace_movie_poster
from db.posters import PosterError, read_poster
from ui.file_picker import choose_file


class PosterLoadThread(QThread):
    def __init__(self, source, parent):
        super().__init__(parent)
        self.source = source
        self.image = b""
        self.error = ""

    def run(self):
        try:
            self.image = read_poster(self.source)
        except PosterError as error:
            self.error = str(error)
        except Exception:
            log_error("Unexpected error loading poster", exc_info=True)
            self.error = "Unable to load the poster. See the AMDb log."


class PosterDialog(QDialog):
    def __init__(self, movies, parent=None, *, missing=True):
        super().__init__(parent)
        self.setWindowTitle("Missing movie posters" if missing else "Choose movie poster")
        self.setAcceptDrops(True)
        self.movies = deque(movies)
        self.missing = missing
        self.saved = {}
        self.thread = None
        self.image = b""

        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setTextFormat(Qt.PlainText)
        self.preview = QLabel(alignment=Qt.AlignCenter)
        self.preview.setMinimumSize(220, 310)
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet("QLabel { border: 1px dashed palette(mid); }")
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)

        search = QPushButton("Search online")
        search.clicked.connect(self.search_online)
        self.browse = QPushButton("Choose image file")
        self.browse.clicked.connect(self.browse_files)
        self.url = QLineEdit(placeholderText="Paste a direct image link")
        self.load_link = QPushButton("Load link")
        self.load_link.clicked.connect(self.load_url)
        self.url.returnPressed.connect(self.load_url)
        self.load_link.setDefault(True)
        self.save = QPushButton("Save poster")
        self.save.clicked.connect(self.save_current)
        self.skip = QPushButton("Skip")
        self.skip.clicked.connect(self.next_movie)
        self.close_dialog = QPushButton("Close")
        self.close_dialog.clicked.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.title)
        layout.addWidget(self.preview)
        layout.addLayout(self.row(search, self.browse))
        layout.addLayout(self.row(self.url, self.load_link))
        layout.addWidget(self.status)
        layout.addLayout(self.row(self.save, self.skip, self.close_dialog))
        self.next_movie()

    @staticmethod
    def row(*widgets):
        layout = QHBoxLayout()
        for widget in widgets:
            layout.addWidget(widget)
        return layout

    def next_movie(self):
        if not self.movies:
            self.accept()
            return
        self.movie_id, self.movie_title, self.year = self.movies.popleft()
        title = f"{self.movie_title} ({self.year})" if self.year else self.movie_title
        self.title.setText(f"No poster found for {title}." if self.missing else title)
        self.preview.setText("Drop an image file or link here")
        self.status.clear()
        self.url.clear()
        self.image = b""
        self.save.setEnabled(False)
        self.skip.setVisible(self.missing)
        self.close_dialog.setText("Skip remaining" if self.movies else "Close")

    def search_online(self):
        query = urlencode({"q": f"{self.movie_title} {self.year or ''} movie poster", "tbm": "isch"})
        if not QDesktopServices.openUrl(QUrl(f"https://www.google.com/search?{query}")):
            self.status.setText("Could not open the web browser.")

    def browse_files(self):
        path = choose_file(self, "Choose poster image")
        if path:
            self.load_source(Path(path))

    def load_url(self):
        self.load_source(self.url.text().strip())

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if self.thread is None and (mime.hasUrls() or mime.hasImage() or mime.hasText()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if self.thread is not None:
            return
        mime = event.mimeData()
        urls = mime.urls()
        if urls and urls[0].isLocalFile():
            source = Path(urls[0].toLocalFile())
        elif mime.hasImage():
            buffer = QBuffer()
            buffer.open(QIODevice.WriteOnly)
            image = mime.imageData()
            if isinstance(image, QPixmap):
                image = image.toImage()
            if not isinstance(image, QImage) or not image.save(buffer, "PNG"):
                self.status.setText("Could not read the dropped image.")
                return
            source = bytes(buffer.data())
        elif urls:
            source = urls[0].toString()
        else:
            source = mime.text().strip()
        self.load_source(source)
        event.acceptProposedAction()

    def load_source(self, source):
        if self.thread is not None:
            return
        if not source:
            self.status.setText("Enter a direct image link or choose a file.")
            return
        self.image = b""
        self.preview.setText("Drop an image file or link here")
        self.status.setText("Loading poster…")
        for button in (self.browse, self.load_link, self.skip, self.close_dialog, self.save):
            button.setEnabled(False)
        self.thread = PosterLoadThread(source, self)
        self.thread.finished.connect(self.poster_loaded)
        self.thread.start()

    def poster_loaded(self):
        thread = self.thread
        self.thread = None
        if thread.error:
            self.status.setText(thread.error)
        else:
            pixmap = QPixmap()
            if pixmap.loadFromData(thread.image):
                self.image = thread.image
                self.preview.setPixmap(pixmap.scaled(220, 310, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                self.status.setText("Select Save poster to use this image.")
            else:
                self.status.setText("Could not display the image.")
        thread.deleteLater()
        for button in (self.browse, self.load_link, self.skip, self.close_dialog):
            button.setEnabled(True)
        self.save.setEnabled(bool(self.image))

    def reject(self):
        if self.thread is None:
            super().reject()

    def save_current(self):
        if self.thread is not None or not self.image:
            return
        try:
            self.saved[self.movie_id] = replace_movie_poster(self.movie_id, self.image)
        except LookupError as error:
            self.status.setText(str(error))
            return
        except (OSError, sqlite3.Error):
            log_error("Could not save edited poster for movie %s", self.movie_id, exc_info=True)
            self.status.setText("Could not save this poster. See the AMDb log.")
            return
        self.next_movie()
