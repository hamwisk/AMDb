import os
import re
import textwrap
from pathlib import Path

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, pyqtSignal, QSignalBlocker, QSize, QUrl
from PyQt5.QtGui import QColor, QImage, QPainter, QDesktopServices
from PyQt5.QtWidgets import QMessageBox, QMainWindow, QDialog, QPushButton, QWidget

from config.paths import asset_path
from db.API_request import MetadataError, get_tt_data
from db.database_operations import u_rate, u_plot, update_movies, get_full_movie_data, get_keywords, u_watch
from ui.ui_movie_details import Ui_movie_details_dialog


def wrap_title(title, year=None, max_width=36):
    if len(title) > max_width:
        title = '<br />'.join(textwrap.wrap(title, width=max_width))
    if year:
        title_with_year = (f"<html><head/><body><p>{title} "
                           f"<span style=\"vertical-align:super;\">({year})</span></p></body></html>")
    else:
        title_with_year = f"<html><head/><body><p>{title}</p></body></html>"
    return title_with_year


class CustomProgressBar(QWidget):
    BADGES = {
        "imdb": ("IMDb", "IMDb", "#8a6200"),
        "rt": ("RT", "Rotten Tomatoes", "#bc3939"),
        "mc": ("MC", "Metacritic", "#307c65"),
        "amdb": ("AMDb", "Your AMDb rating", "#386ea7"),
    }

    def __init__(self, rating, crit, movie_id=None, movie_slug=None):
        super().__init__()
        self.rating = rating or 0
        self.crit = crit.lower()
        self.movie_id = movie_id
        self.movie_slug = movie_slug
        self.badge, full_name, self.badge_color = self.BADGES[self.crit]
        self.setAccessibleName(full_name)
        self.setToolTip(full_name)
        if self.crit != "amdb":
            self.setCursor(Qt.PointingHandCursor)

        self.colour = QImage(asset_path(f"icons/{self.crit}_logo.png"))
        self.greyed = QImage(asset_path(f"icons/{self.crit}_logo_grey.png"))
        if self.crit == "amdb" and self.colour.isNull():
            self.colour = QImage(asset_path("icons/AMDb_logo.png"))
            self.greyed = QImage(asset_path("icons/AMDb_logo_grey.png"))

    def sizeHint(self):
        return QSize(48, 48)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            if self.colour.isNull():
                self.draw_badge(painter)
                return

            size = self.colour.size().scaled(self.size(), Qt.KeepAspectRatio)
            target = QtCore.QRect(QtCore.QPoint(), size)
            target.moveCenter(self.rect().center())
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            if not self.greyed.isNull():
                painter.drawImage(target, self.greyed)
            height = round(target.height() * self.rating / 100)
            painter.setClipRect(target.left(), target.bottom() - height + 1, target.width(), height)
            painter.drawImage(target, self.colour)
        finally:
            painter.end()

    def draw_badge(self, painter):
        box = QtCore.QRect(0, 0, min(self.width(), 86), min(self.height(), 40)).adjusted(2, 1, -2, -1)
        if box.isEmpty():
            return
        box.moveCenter(self.rect().center())
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#3d424a"))
        painter.drawRoundedRect(box, 5, 5)
        height = round(box.height() * self.rating / 100)
        painter.save()
        painter.setClipRect(box.left(), box.bottom() - height + 1, box.width(), height)
        painter.setBrush(QColor(self.badge_color))
        painter.drawRoundedRect(box, 5, 5)
        painter.restore()
        font = painter.font()
        font.setBold(True)
        font.setPointSize(10)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(box.adjusted(0, 1, 0, 1), Qt.AlignCenter, self.badge)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.open_critic_page()

    def open_critic_page(self):
        if self.crit == 'imdb' and self.movie_id:
            url = f'https://www.imdb.com/title/{self.movie_id}/'
        elif self.crit == 'rt' and self.movie_slug:
            url = f'https://www.rottentomatoes.com/m/{self.movie_slug}'
        elif self.crit == 'mc' and self.movie_slug:
            url = f'https://www.metacritic.com/movie/{self.movie_slug}'
        else:
            url = None

        if url:
            QDesktopServices.openUrl(QUrl(url))

    def set_rating(self, rating):
        self.rating = rating
        self.update()


class MovieDetailsDialog(QMainWindow, Ui_movie_details_dialog):
    watched_state_changed = pyqtSignal(int, bool)
    poster_changed = pyqtSignal()

    def __init__(self, movie_id, parent=None):
        super(MovieDetailsDialog, self).__init__(parent)
        self.movie_id = movie_id
        movie = get_full_movie_data(movie_id)
        if movie:
            (self.imdb_id, self.title, self.year, self.rated, self.released, self.poster_path, self.genre, self.runtime,
             self.directors, self.writers, self.actors, self.languages, self.countries, self.plot, self.long_plot,
             self.plot_toggle, self.awards, self.imdb_rating, self.rotten_tomatoes_rating,
             self.metacritic_rating, self.amdb_rating, self.watched, self.path, self.has_parts) = movie
        self.keywords = get_keywords(self.movie_id)

        self.setupUi(self)
        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap(asset_path("amdb.ico")))
        self.setWindowIcon(icon)
        self.setWindowTitle(self.title)
        self.poster_button = QPushButton()
        self.poster_button.clicked.connect(self.edit_poster)
        self.gridLayout_2.addWidget(self.poster_button, 3, 1)
        self.populate_movie_details()

    def populate_movie_details(self):
        title = self.title
        year = self.year
        wrapped_title = wrap_title(title, year)
        self.movie_title_year.setText(f"<html><head/><body><p>{wrapped_title}</p></body></html>")
        self.movie_rated.setText(self.rated)
        self.movie_released.setText(self.released)
        self.movie_runtime.setText(self.runtime)
        self.movie_genre.setText(self.genre.replace(",", ", "))
        self.movie_director.setText(self.directors.replace(",", ", "))
        self.movie_writers.setText(self.writers.replace(",", ", "))
        self.movie_actors.setText(self.actors.replace(",", ", "))

        if self.plot_toggle:
            plot_html = f"<b>Long Plot:</b></p><p>{self.long_plot}"
            self.toggle_plot.setText("Show less")
        else:
            plot_html = f"<b>Plot:</b></p><p>{self.plot}"
        self.movie_plot.setText(plot_html)

        if self.keywords:
            keywords_html = "<b>Keywords:</b><br><ul>" + "".join(
                f"<li>{keyword}</li>" for keyword in self.keywords) + "</ul>"
            self.movie_keywords.setText(keywords_html)

        self.movie_awards.setText(self.awards)

        movie_slug_rt = re.sub(r'\W+', '',
                               self.title.replace(' ', '_').lower())  # Generate slug with underscores
        movie_slug_mc = re.sub(r'[^\w-]', '', self.title.replace(' ', '-').lower())

        if self.imdb_rating is not None:
            rating = self.imdb_rating/10
            self.label_imdb.setText(f"'{rating}/10'")
            progress_bar = CustomProgressBar(self.imdb_rating, 'imdb', movie_id=self.imdb_id)
            self.gridLayout_3.addWidget(progress_bar, 0, 0, 1, 1)
        if self.rotten_tomatoes_rating is not None:
            self.label_rt.setText(f"'{self.rotten_tomatoes_rating}%'")
            progress_bar = CustomProgressBar(self.rotten_tomatoes_rating, 'rt', movie_slug=movie_slug_rt)
            self.gridLayout_3.addWidget(progress_bar, 0, 1, 1, 1)
        if self.metacritic_rating is not None:
            self.label_mc.setText(f"'{self.metacritic_rating}/100'")
            progress_bar = CustomProgressBar(self.metacritic_rating, 'mc', movie_slug=movie_slug_mc)
            self.gridLayout_3.addWidget(progress_bar, 0, 2, 1, 1)

        self.movie_language.setText(self.languages.replace(",", ", "))
        self.movie_country.setText(self.countries.replace(",", ", "))
        self.refresh_poster()

        self.play_movie.clicked.connect(lambda: self.play())
        self.watched_movie.setChecked(bool(self.watched))
        self.watched_movie.toggled.connect(self.set_watched)
        self.toggle_plot.clicked.connect(lambda: self.set_plot())
        self.rate_movie.clicked.connect(self.set_rating)
        self.rating_badge = CustomProgressBar(self.amdb_rating, "amdb")
        self.gridLayout_3.addWidget(self.rating_badge, 0, 3, 1, 1)
        self.refresh_user_rating()

    def refresh_poster(self):
        poster = QtGui.QPixmap(self.poster_path or "")
        if poster.isNull():
            self.movie_poster.setText("No poster")
            self.movie_poster.setAlignment(Qt.AlignCenter)
        else:
            self.movie_poster.setPixmap(poster.scaled(300, 455, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.poster_button.setText("Add poster" if self.poster_is_missing() else "Change poster")

    def poster_is_missing(self):
        poster = self.movie_poster.pixmap()
        return (poster is None or poster.isNull()
                or Path(self.poster_path or "").name == "tt_0000000.png")

    def edit_poster(self):
        from ui.poster_dialog import PosterDialog

        dialog = PosterDialog([(self.movie_id, self.title, self.year)], self, missing=self.poster_is_missing())
        dialog.exec_()
        if self.movie_id in dialog.saved:
            self.poster_path = dialog.saved[self.movie_id]
            self.refresh_poster()
            self.poster_changed.emit()
        dialog.deleteLater()

    def play(self):
        from ui.playback import play_movie
        play_movie(self, self.movie_id, self.path, self.has_parts)

    def set_watched(self, watched):
        if not u_watch(self.movie_id, watched):
            with QSignalBlocker(self.watched_movie):
                self.watched_movie.setChecked(bool(self.watched))
            QMessageBox.warning(self, "Watched status could not be saved", "See the AMDb log.")
            return
        self.watched = watched
        self.refresh_user_rating()
        self.watched_state_changed.emit(self.movie_id, watched)

    def refresh_user_rating(self):
        self.rate_movie.setEnabled(bool(self.watched))
        self.rating_badge.setVisible(bool(self.watched))
        self.label_amdb.setText(f"{self.amdb_rating or 0}%" if self.watched else "")
        self.rating_badge.set_rating(self.amdb_rating or 0)

    def set_rating(self):
        dialog = RatingDialog(initial_rating=self.amdb_rating or 0, parent=self)
        accepted = dialog.exec_() == QDialog.Accepted
        user_rating = dialog.get_rating()
        dialog.deleteLater()
        if not accepted:
            return
        if not u_rate(self.movie_id, user_rating):
            QMessageBox.warning(self, "Rating could not be saved", "See the AMDb log.")
            return
        self.amdb_rating = user_rating
        self.refresh_user_rating()

    def set_plot(self):
        if self.plot_toggle == 1:
            # Condition: User asks to hide long plot
            self.movie_plot.setText(f"<b>Plot:</b></p><p>{self.plot}")
            self.toggle_plot.setText("Show full plot...")
            u_plot(self.movie_id, plot_tog=0)
            self.plot_toggle = 0
        else:
            if self.long_plot:
                # Condition: User asks to show long plot, long plot exists in movies.db
                self.movie_plot.setText(f"<b>Long Plot:</b></p><p>{self.long_plot}")
            else:
                # Condition: User asks to show long plot, long plot needs to be downloaded
                try:
                    new_movie_data = get_tt_data(tt_code=self.imdb_id, long_plot=1)
                except MetadataError as error:
                    QMessageBox.warning(self, "Plot lookup failed", str(error))
                    return
                if new_movie_data.get("Plot"):
                    self.movie_plot.setText(f"<b>Long Plot:</b></p><p>{new_movie_data['Plot']}")
                    movie_ids = [self.movie_id]
                    details = {"long_plot": new_movie_data['Plot']}
                    update_movies(movie_ids, details)

            self.toggle_plot.setText("Show less")
            u_plot(self.movie_id, plot_tog=1)
            self.plot_toggle = 1


class RatingDialog(QDialog):
    def __init__(self, initial_rating, parent=None):
        super(RatingDialog, self).__init__(parent)
        self.setupUi()
        self.update_widgets(initial_rating)

    def setupUi(self):
        self.setObjectName("Dialog")
        self.resize(189, 227)
        self.gridLayout = QtWidgets.QGridLayout(self)
        self.gridLayout.setObjectName("gridLayout")
        self.verticalSlider = QtWidgets.QSlider(self)
        self.verticalSlider.setOrientation(QtCore.Qt.Vertical)
        self.verticalSlider.setObjectName("verticalSlider")
        self.verticalSlider.setMaximum(100)
        self.gridLayout.addWidget(self.verticalSlider, 0, 1, 1, 1)
        self.spinBox = QtWidgets.QSpinBox(self)
        self.spinBox.setObjectName("spinBox")
        self.spinBox.setMaximum(100)
        self.gridLayout.addWidget(self.spinBox, 1, 0, 1, 2)
        self.logo_frame = QtWidgets.QFrame(self)
        self.logo_frame.setMinimumSize(QtCore.QSize(150, 150))
        self.logo_frame.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.logo_frame.setFrameShadow(QtWidgets.QFrame.Raised)
        self.logo_frame.setObjectName("logo_frame")
        self.gridLayout_2 = QtWidgets.QGridLayout(self.logo_frame)
        self.gridLayout_2.setObjectName("gridLayout_2")
        self.gridLayout.addWidget(self.logo_frame, 0, 0, 1, 1)
        self.buttonBox = QtWidgets.QDialogButtonBox(self)
        self.buttonBox.setStandardButtons(QtWidgets.QDialogButtonBox.Cancel | QtWidgets.QDialogButtonBox.Ok)
        self.buttonBox.setObjectName("buttonBox")
        self.gridLayout.addWidget(self.buttonBox, 2, 0, 1, 2)

        self.retranslateUi()
        self.verticalSlider.valueChanged['int'].connect(self.update_widgets)
        self.spinBox.valueChanged['int'].connect(self.update_widgets)
        self.buttonBox.accepted.connect(self.accept)
        self.buttonBox.rejected.connect(self.reject)
        QtCore.QMetaObject.connectSlotsByName(self)

        self.customProgressBar = CustomProgressBar(self.spinBox.value(), 'amdb')
        self.customProgressBar.setObjectName("amdb_rating")
        self.gridLayout_2.addWidget(self.customProgressBar)

    def retranslateUi(self):
        _translate = QtCore.QCoreApplication.translate
        self.setWindowTitle(_translate("Dialog", "Rate Movie"))

    def update_widgets(self, value):
        self.spinBox.blockSignals(True)
        self.verticalSlider.blockSignals(True)
        self.spinBox.setValue(value)
        self.verticalSlider.setValue(value)
        self.customProgressBar.set_rating(value)
        self.spinBox.blockSignals(False)
        self.verticalSlider.blockSignals(False)

    def get_rating(self):
        return self.spinBox.value()
