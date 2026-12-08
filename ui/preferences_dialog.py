# ui/preferences_dialog.py

import os
from pathlib import Path

from PyQt5 import QtGui
from PyQt5.QtCore import QObject, QRunnable, QThreadPool, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton
from PyQt5.QtWidgets import QDialog, QComboBox, QFormLayout, QSpinBox, QMessageBox

from config.paths import asset_path
from db.API_request import MetadataError, request_at
from db.impex import RECOVERY_DIR
from ui.file_picker import choose_file, choose_folder
from ui.appearance import ACCENTS, apply_appearance, read_appearance
from ui.ui_preferences import Ui_Dialog


class ConnectionResult(QObject):
    ready = pyqtSignal(str)


class ConnectionTest(QRunnable):
    def __init__(self, host, key):
        super().__init__()
        self.host = host
        self.key = key
        self.result = ConnectionResult()

    def run(self):
        try:
            response = request_at(self.host, self.key, i="tt0133093")
            message = ("Connection successful." if response.get("Response") == "True"
                       else "The server responded without the expected movie data.")
        except MetadataError as error:
            message = str(error)
        self.result.ready.emit(message)


class PreferencesDialog(QDialog, Ui_Dialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.toolBox.ensurePolished()
        metrics = self.toolBox.fontMetrics()
        self.toolBox.setFixedWidth(max(250, 32 + max(
            metrics.horizontalAdvance(self.toolBox.itemText(index)) for index in range(self.toolBox.count())
        )))

        # Store the ConfigHandler instance
        self.config_handler = config

        # Initialize UI and load preferences
        self.init_ui()

        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap(asset_path("amdb.ico")))
        self.setWindowIcon(icon)

        self.load_preferences()

        # Connect signals and slots
        self.connect_signals()

    def init_ui(self):
        """Initialize UI components and additional setup."""
        layout = QFormLayout(self.Display)
        theme, text_size, title_size, accent = read_appearance(self.config_handler)
        self.theme = QComboBox()
        self.theme.addItems(["System", "Light", "Dark"])
        self.theme.setCurrentText(theme)
        layout.addRow("Theme", self.theme)
        self.text_size = QSpinBox()
        self.text_size.setRange(8, 18)
        self.text_size.setSuffix(" pt")
        self.text_size.setValue(text_size)
        layout.addRow("Interface text size", self.text_size)
        self.title_size = QSpinBox()
        self.title_size.setRange(12, 32)
        self.title_size.setSuffix(" pt")
        self.title_size.setValue(title_size)
        layout.addRow("Poster title size", self.title_size)
        self.accent = QComboBox()
        self.accent.addItems(ACCENTS.keys())
        self.accent.setCurrentText(accent)
        layout.addRow("Selected catalogue tab colour", self.accent)

        self.startup_view = self.choice(layout, "Open catalogue in", "Display", "startup_view",
                                        {"last": "Last used", "grid": "Poster grid", "list": "List"})
        self.poster_size = self.choice(layout, "Poster size", "Display", "poster_size",
                                       {"small": "Small", "medium": "Medium", "large": "Large"}, "medium")
        preview = QFrame()
        preview.setFrameShape(QFrame.Box)
        preview.setAccessibleName("Poster size preview")
        self.poster_size.currentIndexChanged.connect(
            lambda: preview.setFixedSize(*[(42, 63), (60, 90), (72, 108)][self.poster_size.currentIndex()]))
        self.poster_size.currentIndexChanged.emit(self.poster_size.currentIndex())
        layout.addRow("Size preview", preview)

        folders = QFormLayout(self.File)
        self.movie_folder = self.path_field(folders, "Movie folder", "Folders", "movie_folder")
        self.backup_folder = self.path_field(folders, "Backup folder", "Folders", "backup_folder")

        notifications = QFormLayout(self.Notification)
        self.poster_review = self.choice(notifications, "Missing posters", "Movie", "poster_review",
                                         {"manual": "Review after import", "during": "Offer review during import",
                                          "prompt": "Open review automatically after import"})

        search = QFormLayout(self.Search)
        self.remember_filters = self.checkbox(search, "Reopen with my last filters", "Display", "remember_filters")

        updates = QFormLayout(self.Update)
        releases = QPushButton("Check for updates")
        releases.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://github.com/hamwisk/AMDb/releases")))
        updates.addRow(releases)
        updates.addRow(QLabel("Opens AMDb releases on GitHub."))

        playback = QFormLayout(self.General)
        self.player = self.path_field(playback, "Playback application", "Playback", "player", executable=True)

        backup = QFormLayout(self.Backup)
        self.before_replace = self.checkbox(backup, "Back up before replacing or resetting the catalogue",
                                            "Backup", "before_replace")
        last = self.config_handler.get_config_option("Backup", "last_backup", "")
        self.last_backup = QLabel(last or "No backup recorded")
        self.last_backup.setWordWrap(True)
        backup.addRow("Last successful backup", self.last_backup)
        location = Path(last).parent if last else (Path(self.backup_folder.text()) if self.backup_folder.text() else RECOVERY_DIR)
        open_backup = QPushButton("Open backup folder")
        open_backup.setEnabled(location.is_dir())
        open_backup.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(location))))
        backup.addRow(open_backup)

        self.lineEdit_key.setEchoMode(QLineEdit.Password)
        self.show_api_key = QCheckBox("Show API key")
        self.show_api_key.toggled.connect(
            lambda checked: self.lineEdit_key.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password))
        self.formLayout.addRow(self.show_api_key)
        self.pushButton_API_man.setText("Test connection")
        self.pushButton_API_man.clicked.connect(self.test_connection)
        self.connection_status = QLabel()
        self.connection_status.setWordWrap(True)
        self.formLayout.addRow(self.connection_status)
        self.r_type_s.setText("Try an exact match first")
        self.r_type_a.setText("Choose from search results")

        # Populate API server dropdown
        api_ops = sorted(self.config_handler.get_config_option('API server', 'options').split(', '))
        for api in api_ops:
            self.API_server.addItem(api)

    def choice(self, layout, label, section, key, choices, default=None):
        box = QComboBox()
        for value, text in choices.items():
            box.addItem(text, value)
        index = box.findData(self.config_handler.get_config_option(section, key, default))
        box.setCurrentIndex(max(0, index))
        layout.addRow(label, box)
        return box

    def checkbox(self, layout, text, section, key):
        box = QCheckBox(text)
        box.setChecked(self.config_handler.get_config_option(section, key, "False") == "True")
        layout.addRow(box)
        return box

    def path_field(self, layout, label, section, key, *, executable=False):
        field = QLineEdit(self.config_handler.get_config_option(section, key, ""))
        field.setPlaceholderText("System default" if executable else "Home folder")
        field.setReadOnly(True)
        browse = QPushButton("Choose…")
        clear = QPushButton("Use default")
        clear.clicked.connect(field.clear)

        def select():
            if executable:
                path = choose_file(self, "Choose Playback Application", field.text() or str(Path.home()))
                if path and (not os.path.isfile(path) or not os.access(path, os.X_OK)):
                    QMessageBox.warning(self, "Choose an executable", "Choose the media player's executable file.")
                    return
            else:
                path = choose_folder(self, f"Choose {label}", field.text() or None)
            if path:
                field.setText(path)

        browse.clicked.connect(select)
        row = QHBoxLayout()
        row.addWidget(field)
        row.addWidget(browse)
        row.addWidget(clear)
        layout.addRow(label, row)
        return field

    def test_connection(self):
        self.pushButton_API_man.setEnabled(False)
        self.connection_status.setText("Testing…")
        test = ConnectionTest(self.lineEdit_host.text().strip(), self.lineEdit_key.text().strip())
        test.result.ready.connect(self.connection_finished)
        QThreadPool.globalInstance().start(test)

    def connection_finished(self, message):
        self.connection_status.setText(message)
        self.pushButton_API_man.setEnabled(True)

    def load_preferences(self):
        """Load existing preferences into the UI."""
        # Load API settings
        api_selected = self.config_handler.get_config_option('API server', 'set')
        self.API_server.setCurrentText(api_selected)
        self.lineEdit_host.setText(self.config_handler.get_config_option('API url', api_selected))
        self.lineEdit_key.setText(self.config_handler.get_config_option('API keys', api_selected))

        # Load request type preferences
        request_type = self.config_handler.get_config_option('API server', 'r_type', default='get')
        if request_type == 'get':
            self.r_type_s.setChecked(True)
        else:
            self.r_type_a.setChecked(True)

    def connect_signals(self):
        """Connect UI components to their corresponding slots."""
        self.toolBox.currentChanged.connect(self.update_stacked_widget)
        self.buttonBox.accepted.connect(self.apply_preferences)
        self.API_server.currentIndexChanged.connect(self.on_api_server_changed)

    def apply_preferences(self):
        """Apply and save the preferences."""
        provider = self.API_server.currentText()
        settings = {
            "API server": {"set": provider, "r_type": "get" if self.r_type_s.isChecked() else "search"},
            "API url": {provider: self.lineEdit_host.text()},
            "API keys": {provider: self.lineEdit_key.text()},
            "Display": {"theme": self.theme.currentText(), "text_size": self.text_size.value(),
                        "title_size": self.title_size.value(), "tab_accent": self.accent.currentText(),
                        "startup_view": self.startup_view.currentData(), "poster_size": self.poster_size.currentData(),
                        "remember_filters": self.remember_filters.isChecked()},
            "Folders": {"movie_folder": self.movie_folder.text(), "backup_folder": self.backup_folder.text()},
            "Playback": {"player": self.player.text()},
            "Movie": {"poster_review": self.poster_review.currentData()},
            "Backup": {"before_replace": self.before_replace.isChecked()},
        }
        try:
            self.config_handler.set_config_options(settings)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not save preferences", str(error))
            return
        apply_appearance(self.config_handler)
        self.accept()

    def update_stacked_widget(self, index):
        """Update the current page in the stacked widget when the toolbox tab is changed."""
        self.stackedWidget.setCurrentIndex(index)

    def on_api_server_changed(self, index):
        """Handle API server selection change."""
        api_selected = self.API_server.itemText(index)
        self.lineEdit_host.setText(self.config_handler.get_config_option('API url', api_selected))
        self.lineEdit_key.setText(self.config_handler.get_config_option('API keys', api_selected))
