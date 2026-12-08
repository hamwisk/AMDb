from PyQt5 import QtGui, QtCore
from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QListWidgetItem, QMessageBox

from config.paths import asset_path
from db.API_request import MetadataError, get_tt_data
from db.posters import poster_image
from ui.ui_search_dialog import Ui_Dialog


class MovieSelectionDialog(QDialog, Ui_Dialog):
    def __init__(self, movie_options, parent=None):
        super().__init__(parent)
        self.movie_options = movie_options['options']
        self.path = movie_options['path']

        self.setupUi(self)
        self.setWindowTitle("Select Movie")
        self.set_icon()

        self.tt_edit.setPlaceholderText("IMDb ID, e.g. tt0123432")
        self.tt_edit.installEventFilter(self)
        self.pushButton.setMaximumWidth(16777215)
        self.pushButton.setText("Look up")
        self.pushButton.setAutoDefault(False)
        self.pushButton.clicked.connect(self.add_movie_option)
        self.ok_button = self.buttonBox.button(QDialogButtonBox.Ok)

        self.label.setText(f"Select the correct movie:\n{self.path}")
        # Populate the list widget and set the initial poster
        self.populate_list()
        self.movie_list_widget.currentItemChanged.connect(self.update_selection)
        self.update_selection()

    def eventFilter(self, watched, event):
        if watched is self.tt_edit and event.type() == QtCore.QEvent.KeyPress:
            if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                if not event.isAutoRepeat():
                    self.add_movie_option()
                return True
        return super().eventFilter(watched, event)

    def accept(self):
        if self.selected_movie() is not None:
            super().accept()

    def set_icon(self):
        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap(asset_path("amdb.ico")))
        self.setWindowIcon(icon)

    def populate_list(self):
        # Populate the list widget with movie titles
        self.movie_list_widget.clear()
        for movie in self.movie_options:
            title = movie.get('title')
            year = movie.get('year')
            item = QListWidgetItem(f"{title} ({year})")
            item.setData(QtCore.Qt.UserRole, movie)
            self.movie_list_widget.addItem(item)

    def update_selection(self):
        movie = self.selected_movie()
        self.ok_button.setEnabled(movie is not None)
        self.set_poster(movie.get("poster") if movie else None)

    def set_poster(self, poster_path):
        pixmap = QtGui.QPixmap()
        if poster_path:
            pixmap.loadFromData(poster_path)
        if pixmap.isNull():
            self.poster_preview.clear()
        else:
            self.poster_preview.setPixmap(pixmap.scaled(self.poster_preview.size(), QtCore.Qt.KeepAspectRatio))

    def selected_movie(self):
        current_item = self.movie_list_widget.currentItem()
        if current_item:
            return current_item.data(QtCore.Qt.UserRole)
        return None

    def add_movie_option(self):
        imdb_id = self.tt_edit.text().strip().lower()
        if not imdb_id.startswith("tt") or not imdb_id[2:].isdigit():
            QMessageBox.information(self, "IMDb ID required", "Enter an IMDb ID such as tt0123432.")
            return

        for index, option in enumerate(self.movie_options):
            if option["imdb_id"] == imdb_id:
                self.movie_list_widget.setCurrentRow(index)
                self.movie_list_widget.setFocus()
                return

        try:
            movie_data = get_tt_data(imdb_id, long_plot=0)
        except MetadataError as error:
            QMessageBox.warning(self, "Metadata lookup failed", str(error))
            return
        if (movie_data.get("Response") == "True" and movie_data.get("imdbID")
                and movie_data.get("Title")):
            title = movie_data.get('Title')
            year = movie_data.get('Year')
            imdb_id = movie_data.get('imdbID')
            poster = poster_image(movie_data.get('Poster'))
            movie = {
                'imdb_id': imdb_id,
                'title': title,
                'year': year,
                'poster': poster,
                'path': self.path
            }
            self.movie_options.append(movie)  # Add movie option to list
            self.populate_list()
            self.movie_list_widget.setCurrentRow(len(self.movie_options) - 1)
            self.movie_list_widget.setFocus()
        else:
            QMessageBox.information(self, "Movie not found", "Check the IMDb ID and try again.")
