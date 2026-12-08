# ui/mainwindow.py

import json
import sqlite3

from PyQt5 import QtGui, QtWidgets, QtCore
from PyQt5.QtCore import Qt, pyqtSlot, QThread, QTimer
from PyQt5.QtWidgets import QMainWindow, QListWidget, QDialog, QLabel, QVBoxLayout, QProgressBar, QPushButton, QMessageBox

from config.paths import LOG_PATH, asset_path
from config.logger import log_error, log_info
from db.database_operations import keyword_scan, get_movies, movies_missing_posters
from db.make_new import reset_amdb
from db.movie_processing_thread import MovieProcessingThread
from db.verify_database import VerifyDatabaseWorker
from ui.fix_dialog import FixPathDialog
from ui.populate_display import create_grid_items, create_list_items, poster_dimensions
from ui.preferences_dialog import PreferencesDialog
from ui.search_criteria import SearchToolboxHandler
from ui.ui_main_window import Ui_MovieCat
from ui.view_log import ViewLog


class MainApp(QMainWindow):
    def __init__(self, config, splash):
        super().__init__()
        self.paths_to_fix = []  # List to queue paths that need fixing
        self.movies_to_search = []
        self.current_search_dialog = None
        self.current_fix_dialog = None
        self.import_active = False
        self.import_added = 0
        self.import_skipped = 0
        self.import_failures = []
        self.import_missing_posters = []
        self.poster_review_dialog = None
        self.toolbar_widget = None
        self.batch_operations_toolbar = None
        self.len_movies = None
        self.loaded_movies = None
        self.selected_keywords = []
        self.movie_processing_thread = None
        self.progress_bar = None
        self.previously_selected_tab = None
        self.selected_movies = None
        self.selected_style = None
        self.unselected_style = None
        self.thread = None
        self.worker = None

        self.ui = Ui_MovieCat()
        self.ui.setupUi(self)
        self.config_handler = config
        self.splash = splash
        self.toolbox_handler = SearchToolboxHandler(self.ui, params='init')

        self.search_keyword_debounce = QTimer()
        self.search_crit_debounce = QTimer()
        self.display_flow_debounce_timer = QTimer()

        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap(asset_path("amdb.ico")))
        self.setWindowIcon(icon)

        # Initialize display mode and search column as class-level variables
        self.display_mode = self.config_handler.get_config_option("Display", "startup_view", "last")
        if self.display_mode not in ("grid", "list"):
            self.display_mode = self.config_handler.get_config_option("Display", "display_mode", "grid")
        self.search_col = int(self.config_handler.get_config_option('Sort', 'method'))
        self.reverse_mode = self.config_handler.get_config_option('Sort', 'descending')

        # Set the main window size
        window_width = int(self.config_handler.get_config_option('Display', 'window_width', default=1144))
        window_height = int(self.config_handler.get_config_option('Display', 'window_height', default=567))
        self.resize(window_width, window_height)

        # Create the result_window
        self.result_window = QListWidget()
        self.result_window.setViewMode(QtWidgets.QListView.IconMode)
        self.result_window.setFlow(QtWidgets.QListView.LeftToRight)

        # Define lazy-loading params
        self.load_size = 50  # Number of movies to load at a time
        self.current_offset = 0
        self.movie_details = []  # Store all fetched movie details

        # Override the wheelEvent method for result_window
        def wheel_event(event):
            delta_boost = 1
            delta = (-event.angleDelta().y()) * delta_boost
            if event.modifiers() & Qt.ControlModifier:
                x = self.result_window.horizontalScrollBar().value()
                self.result_window.horizontalScrollBar().setValue(x - delta)
            if event.modifiers() & Qt.ShiftModifier:
                y = self.result_window.verticalScrollBar().value()
                # Multiply the delta by 0.1 when Shift is pressed and convert to integer
                self.result_window.verticalScrollBar().setValue(int(y + (0.1 * delta)))
            else:
                y = self.result_window.verticalScrollBar().value()
                self.result_window.verticalScrollBar().setValue(int(y + delta))

        self.result_window.wheelEvent = wheel_event

        self.setup_filter_sidebar()
        self.setup_timers()
        self.setup_connections()
        self.restore_filters()

        self.on_tab_changed()
        self.display_flow()
        self.display_update('init')

    def setup_filter_sidebar(self):
        self.filter_sidebar = QtWidgets.QWidget()
        self.filter_sidebar.setObjectName("filter_sidebar")
        filters = QVBoxLayout(self.filter_sidebar)
        filters.setContentsMargins(6, 4, 6, 4)
        self.ui.toolBox.setMaximumWidth(16777215)
        self.ui.toolBox.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        filters.addWidget(self.ui.toolBox)
        filters.addWidget(self.ui.filter_clear)

        self.filter_action = QtWidgets.QAction("Show Filters", self)
        self.filter_action.setCheckable(True)
        self.filter_action.setShortcut("Ctrl+Shift+F")
        self.ui.menuView.insertAction(self.ui.actionGrid_View, self.filter_action)

        catalogue = QtWidgets.QWidget()
        catalogue_layout = QVBoxLayout(catalogue)
        catalogue_layout.setContentsMargins(0, 4, 0, 0)
        filter_button = QtWidgets.QToolButton(catalogue)
        filter_button.setDefaultAction(self.filter_action)
        controls = QtWidgets.QHBoxLayout()
        controls.addWidget(filter_button)
        self.active_filters = QLabel()
        self.active_filters.setTextFormat(Qt.PlainText)
        self.active_filters.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        controls.addWidget(self.active_filters, 1)
        self.review_posters_button = QPushButton("Review posters")
        self.review_posters_button.clicked.connect(self.review_posters)
        controls.addWidget(self.review_posters_button)
        catalogue_layout.addLayout(controls)
        catalogue_layout.addWidget(self.ui.display_tabs, stretch=1)

        self.catalogue_splitter = QtWidgets.QSplitter(Qt.Horizontal, self.ui.centralwidget)
        self.catalogue_splitter.setHandleWidth(7)
        self.catalogue_splitter.setChildrenCollapsible(False)
        self.catalogue_splitter.setOpaqueResize(False)
        self.catalogue_splitter.addWidget(self.filter_sidebar)
        self.catalogue_splitter.addWidget(catalogue)
        self.catalogue_splitter.setStretchFactor(0, 0)
        self.catalogue_splitter.setStretchFactor(1, 1)
        self.ui.gridLayout.addWidget(self.catalogue_splitter, 0, 0, 2, 2)

        try:
            self.filter_width = max(180, int(self.config_handler.get_config_option("Display", "filter_width", 250)))
        except (ValueError, TypeError):
            self.filter_width = 250
        shown = self.config_handler.get_config_option("Display", "filters_visible", "True") == "True"
        self.catalogue_splitter.setSizes([self.filter_width, max(1, self.width() - self.filter_width)])
        self.filter_sidebar.setVisible(shown)
        self.filter_action.setChecked(shown)
        self.filter_action.toggled.connect(self.set_filters_visible)
        self.catalogue_splitter.splitterMoved.connect(lambda *_: self.display_flow_debounce_timer.start())

    def set_filters_visible(self, visible):
        if not visible:
            self.filter_width = self.catalogue_splitter.sizes()[0] or self.filter_width
        self.filter_sidebar.setVisible(visible)
        if visible:
            self.catalogue_splitter.setSizes([self.filter_width,
                                             max(1, self.catalogue_splitter.width() - self.filter_width)])
        self.display_flow_debounce_timer.start()

    def setup_timers(self):
        # Set up a timer for debouncing search criteria
        self.search_crit_debounce.setInterval(250)
        self.search_crit_debounce.setSingleShot(True)
        self.search_crit_debounce.timeout.connect(lambda: self.display_update('scan'))
        # Set up a timer for debouncing search keyword
        self.search_keyword_debounce.setInterval(250)
        self.search_keyword_debounce.setSingleShot(True)
        self.search_keyword_debounce.timeout.connect(lambda: self.display_update('keyword'))
        # Set up a timer for debouncing display_flow
        self.display_flow_debounce_timer.setInterval(240)
        self.display_flow_debounce_timer.setSingleShot(True)
        self.display_flow_debounce_timer.timeout.connect(self.display_flow)

    def setup_connections(self):
        # Connect the scroll event
        self.result_window.verticalScrollBar().valueChanged.connect(self.lazy_load_more)

        # Connect the currentChanged and itemSelectionChanged signals
        self.ui.display_tabs.currentChanged.connect(self.on_tab_changed)
        self.result_window.itemSelectionChanged.connect(self.result_select)

        # Connect signals and slots for the menu bar: File
        self.ui.actionAdd_Movies.triggered.connect(self.add_movies)
        self.ui.actionImport_Database.triggered.connect(self.db_import)
        self.ui.actionExport_Database.triggered.connect(self.db_backup)
        self.ui.actionClose.triggered.connect(self.close)

        # Connect signals and slots for the menu bar: Edit
        self.ui.actionVerify_Paths.triggered.connect(self.verify_paths)
        self.ui.actionReset_Data.triggered.connect(self.reset_catalogue)
        self.ui.actionPreferences.triggered.connect(self.preferences)

        # Connect signals and slots for the menu bar: View
        if self.display_mode == 'grid':
            self.ui.actionGrid_View.setChecked(True)
        else:
            self.ui.actionGrid_View.setChecked(False)
        self.ui.actionGrid_View.triggered.connect(
            lambda checked=self.ui.actionGrid_View.isChecked(): self.set_view(checked))
        self.ui.actionAdded.triggered.connect(lambda: self.set_sort_method('0'))
        self.ui.actionTitle.triggered.connect(lambda: self.set_sort_method('1'))
        self.ui.actionYear.triggered.connect(lambda: self.set_sort_method('2'))
        self.ui.actionDescending.triggered.connect(lambda: self.set_sort_method('3'))
        if self.config_handler.get_config_option('Sort', 'descending') == 'True':
            self.ui.actionDescending.setChecked(True)
        self.ui.actionView_Log.triggered.connect(self.view_log)
        self.ui.actionInfo.triggered.connect(self.view_splash)

        # Connect signals and slots for the menu bar: Window
        self.ui.actionMinimise.triggered.connect(self.showMinimized)
        self.ui.actionMaximise.triggered.connect(self.showMaximized)
        self.ui.actionFull_Screen.triggered.connect(self.showFullScreen)

        # Connect the signals for basic search criteria
        self.ui.watched_checkBox.stateChanged.connect(lambda: self.display_update('w:0'))
        self.ui.watched_checkBox.stateChanged.connect(self.display_update_debounce)
        self.ui.unwatched_checkBox.stateChanged.connect(lambda: self.display_update('w:1'))
        self.ui.unwatched_checkBox.stateChanged.connect(self.display_update_debounce)
        self.ui.rating_select.valueChanged.connect(self.display_update_debounce)
        self.ui.title_edit.textChanged.connect(self.display_update_debounce)
        self.ui.director_edit.textChanged.connect(self.display_update_debounce)
        self.ui.actor_edit.textChanged.connect(self.display_update_debounce)
        self.ui.language_edit.currentIndexChanged.connect(self.display_update_debounce)
        self.ui.country_edit.currentIndexChanged.connect(self.display_update_debounce)
        self.ui.mparating_list.itemSelectionChanged.connect(self.display_update_debounce)

        # Connect the signals for date search criteria
        self.ui.year_radio.toggled['bool'].connect(lambda: self.display_update('year'))
        self.ui.year_radio.toggled['bool'].connect(self.ui.year_edit.setEnabled)
        self.ui.year_edit.valueChanged.connect(lambda: self.display_update('year'))
        self.ui.decade_radio.toggled['bool'].connect(lambda: self.display_update('decade'))
        self.ui.decade_radio.toggled['bool'].connect(self.ui.decade_edit.setEnabled)
        self.ui.decade_edit.valueChanged.connect(lambda: self.display_update('decade'))
        self.ui.date_tabs.currentChanged.connect(lambda: self.display_update('range'))
        self.ui.minrange_edit.valueChanged.connect(self.display_update_debounce)
        self.ui.minrange_edit.valueChanged.connect(lambda: self.display_update('max_range'))
        self.ui.maxrange_edit.valueChanged.connect(self.display_update_debounce)
        self.ui.maxrange_edit.valueChanged.connect(lambda: self.display_update('min_range'))

        # Connect the signals for genre search criteria
        self.ui.genre_include.itemSelectionChanged.connect(self.display_update_debounce)
        self.ui.genre_exclude.itemSelectionChanged.connect(self.display_update_debounce)

        # Connect the signals for keyword search criteria
        self.ui.keywords_edit.textChanged.connect(self.keyword_update_debounce)
        self.ui.keywords.itemClicked.connect(self.toggle_selected_keyword)

        # Connect the signals for clear functions
        self.ui.filter_clear.released.connect(lambda: self.display_update('c:0'))
        self.ui.basicfilter_clear.released.connect(lambda: self.display_update('c:1'))
        self.ui.date_clear.released.connect(lambda: self.display_update('c:2'))
        self.ui.genre_clear.released.connect(lambda: self.display_update('c:3'))
        self.ui.keyword_clear.released.connect(lambda: self.display_update('c:4'))

    @pyqtSlot()
    def add_movies(self):
        if self.import_active:
            return

        self.review_posters_button.setText("Review posters")
        from db.add_movies import extract_movie_details
        from ui.add_movies import AddMoviesUI

        extensions = self.config_handler.get_config_option("Movie", "movie_extensions")
        try:
            categories = extract_movie_details(self, extensions)
        except Exception:
            log_error("Could not scan for movies", exc_info=True)
            QMessageBox.warning(self, "Scan failed", "Could not scan for movies. See the AMDb log.")
            return
        if not any(categories):
            return
        dialog = AddMoviesUI(*categories, parent=self)
        if dialog.exec_() != QDialog.Accepted or not dialog.selected_movies:
            return

        self.import_added = self.import_skipped = 0
        self.import_failures.clear()
        self.import_missing_posters = []
        self.set_import_active(True)
        request_type = self.config_handler.get_config_option("API server", "r_type", default="get")
        self.start_import_worker(dialog.selected_movies, request_type)

    def set_import_active(self, active):
        self.import_active = active
        self.review_posters_button.setEnabled(not active)
        for action in (self.ui.actionAdd_Movies, self.ui.actionImport_Database, self.ui.actionExport_Database,
                       self.ui.actionReset_Data, self.ui.actionVerify_Paths, self.ui.actionPreferences):
            action.setEnabled(not active)

    def start_import_worker(self, movies, request_type):
        thread = MovieProcessingThread(movies, request_type, self)
        self.movie_processing_thread = thread
        thread.progress.connect(self.update_progress)
        thread.poster_missing.connect(self.offer_poster_review)
        thread.finished.connect(self.worker_thread_finished)
        self.update_progress(0)
        thread.start()

    @pyqtSlot()
    def worker_thread_finished(self):
        thread = self.movie_processing_thread
        self.import_added += thread.added
        self.import_skipped += thread.skipped
        self.import_failures.extend(thread.failures)
        self.import_missing_posters.extend(thread.missing_posters)
        self.movies_to_search.extend(thread.search_results)
        self.movie_processing_thread = None
        thread.deleteLater()
        if self.poster_review_dialog is None:
            self.show_next_search_dialog()

    def offer_poster_review(self):
        if self.config_handler.get_config_option("Movie", "poster_review") == "during":
            self.review_posters_button.setEnabled(True)
            self.review_posters_button.setText("Missing posters · Review")

    def show_next_search_dialog(self):
        if not self.movies_to_search:
            self.processing_complete()
            return

        from ui.search_dialog import MovieSelectionDialog
        result = self.movies_to_search.pop(0)
        dialog = MovieSelectionDialog(result, self)
        self.current_search_dialog = dialog
        dialog.finished.connect(self.on_search_dialog_closed)
        dialog.open()

    @pyqtSlot(int)
    def on_search_dialog_closed(self, result):
        dialog = self.sender()
        if dialog is None or dialog is not self.current_search_dialog:
            return

        movie = dialog.selected_movie() if result == QDialog.Accepted else None
        self.current_search_dialog = None
        dialog.deleteLater()
        if movie:
            self.start_import_worker([movie], "selected")
        else:
            self.import_skipped += 1
            QTimer.singleShot(0, self.show_next_search_dialog)

    def processing_complete(self):
        if self.progress_bar is not None:
            self.statusBar().removeWidget(self.progress_bar)
            self.progress_bar.deleteLater()
            self.progress_bar = None
        self.set_import_active(False)
        self.display_update("scan")

        summary = (f"Added {self.import_added}, skipped {self.import_skipped}, "
                   f"failed {len(self.import_failures)}. Missing posters: {len(self.import_missing_posters)}.")
        if self.import_failures:
            QMessageBox.warning(self, "Movie import finished", f"{summary}\n\n{self.import_failures[0]}")
        else:
            self.statusBar().showMessage(summary, 12000)

        if (self.import_missing_posters and
                self.config_handler.get_config_option("Movie", "poster_review", "manual") == "prompt"):
            self.open_poster_review(self.import_missing_posters)

    def review_posters(self):
        if self.poster_review_dialog is not None:
            return
        try:
            movies = movies_missing_posters()
        except sqlite3.Error:
            log_error("Could not list missing posters", exc_info=True)
            QMessageBox.warning(self, "Could not review posters", "See the AMDb log.")
            return
        if not movies:
            self.statusBar().showMessage("Every movie has a poster.", 5000)
            return
        self.open_poster_review(movies)

    def open_poster_review(self, movies):
        from ui.poster_dialog import PosterDialog
        dialog = PosterDialog(movies, self)
        self.poster_review_dialog = dialog
        dialog.finished.connect(self.finish_poster_review)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def finish_poster_review(self):
        self.poster_review_dialog = None
        self.review_posters_button.setText("Review posters")
        self.display_update_debounce()
        if self.import_active and self.movie_processing_thread is None:
            self.show_next_search_dialog()

    def restore_filters(self):
        if self.config_handler.get_config_option("Display", "remember_filters") != "True":
            return
        try:
            criteria = json.loads(self.config_handler.get_config_option("Display", "saved_filters", "{}"))
        except (ValueError, TypeError):
            return
        if not isinstance(criteria, dict):
            return
        self.toolbox_handler.restore(criteria)
        keywords = criteria.get("keywords_included", [])
        if isinstance(keywords, list):
            self.selected_keywords = [word for word in keywords if isinstance(word, str)]
            self.ui.keywords.addItems(self.selected_keywords)
            self.ui.keywords.selectAll()

    @pyqtSlot(int)
    def update_progress(self, progress):
        self.statusBar().clearMessage()
        if self.progress_bar is None:
            self.progress_bar = QProgressBar(self)
            self.statusBar().addWidget(self.progress_bar)
        self.progress_bar.setValue(progress)

    @pyqtSlot()
    def db_backup(self):
        from db.impex import export_db
        export_db(self)

    @pyqtSlot()
    def db_import(self):
        from db.impex import import_db
        if import_db(self):
            self.refresh_replaced_catalogue()

    @pyqtSlot()
    def reset_catalogue(self):
        if reset_amdb(self):
            self.refresh_replaced_catalogue()
            self.statusBar().showMessage("Database reset.", 8000)

    def refresh_replaced_catalogue(self):
        from ui.movie_details import MovieDetailsDialog
        for details in self.findChildren(MovieDetailsDialog):
            details.close()
            details.deleteLater()
        self.result_window.movie_details_dialogs.clear()
        self.selected_keywords.clear()
        self.ui.keywords.clear()
        self.toolbox_handler.region_set()
        self.display_update("scan")

    def closeEvent(self, event):
        if self.import_active:
            self.statusBar().showMessage("Wait for the movie import to finish before closing AMDb.", 5000)
            event.ignore()
            return
        log_info("Closing application")

        try:
            self.config_handler.set_config_options({"Display": {
                "window_width": self.width(),
                "window_height": self.height(),
                "filter_width": self.catalogue_splitter.sizes()[0] or self.filter_width,
                "filters_visible": self.filter_action.isChecked(),
                "saved_filters": json.dumps(self.toolbox_handler.get_search_criteria())
                if self.config_handler.get_config_option("Display", "remember_filters") == "True" else "{}",
            }})
        except OSError as error:
            log_error("Could not save window layout: %s", error)

        # Log the end of the program and close
        log_info("AMDb program finished")
        super().closeEvent(event)

    def resizeEvent(self, event):
        # Call the debounced display_flow when the window is resized
        self.display_flow_debounce_timer.start()

        # Continue with any other actions you want to take on resize
        super().resizeEvent(event)

    @pyqtSlot()
    def verify_paths(self):
        verify_dialog = QDialog(self)
        verify_dialog.setWindowTitle("Verifying Database")

        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap(asset_path("amdb.ico")))
        verify_dialog.setWindowIcon(icon)

        layout = QVBoxLayout()

        label = QLabel("Repairing broken movie paths... Please wait.")
        layout.addWidget(label)

        # Create a progress bar
        progress_bar = QProgressBar(self)
        progress_bar.setGeometry(10, 10, 200, 25)
        layout.addWidget(progress_bar)
        progress_bar.setValue(0)

        cancel_button = QPushButton("Cancel")  # Sends signal to worker to stop
        layout.addWidget(cancel_button)
        verify_dialog.setLayout(layout)

        # Set up the worker and thread
        self.thread = QThread()
        self.worker = VerifyDatabaseWorker()
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.finished.connect(verify_dialog.close)

        self.worker.progress.connect(progress_bar.setValue)
        self.worker.unfixed.connect(self.queue_fix_dialog)  # Connect the unfixed signal to queue_fix_dialog
        cancel_button.clicked.connect(self.worker.stop)
        cancel_button.clicked.connect(self.thread.quit)

        self.thread.start()
        verify_dialog.exec()

        # Show the verification finished message
        QMessageBox.information(self, "Database Verification Finished",
                                "Verification has finished. Please check the log for details.", QMessageBox.Ok)

    @pyqtSlot(tuple)
    def queue_fix_dialog(self, movie_data):
        self.paths_to_fix.append(movie_data)
        if not self.current_fix_dialog:
            self.show_next_fix_dialog()

    def show_next_fix_dialog(self):
        if self.paths_to_fix:
            movie_data = self.paths_to_fix.pop(0)
            self.current_fix_dialog = FixPathDialog(movie_data[0], self)
            self.current_fix_dialog.finished.connect(self.on_fix_dialog_closed)
            self.current_fix_dialog.exec()

    def on_fix_dialog_closed(self):
        self.current_fix_dialog = None
        self.show_next_fix_dialog()

    @pyqtSlot()
    def preferences(self):
        preferences_dialog = PreferencesDialog(config=self.config_handler, parent=self)
        if preferences_dialog.exec():
            self.display_flow()
            self.display_update_debounce()

    @pyqtSlot()
    def view_log(self):
        log_path = LOG_PATH
        view_log_dialog = ViewLog(log_path, self)
        view_log_dialog.exec_()  # Use exec_() to display the dialog modal

    @pyqtSlot()
    def set_view(self, checked):
        setting = 'grid' if checked else 'list'
        self.config_handler.set_config_option('Display', 'display_mode', setting)
        self.display_mode = setting  # Update the class-level variable
        self.display_flow_debounce_timer.start()
        self.on_tab_changed()

    @pyqtSlot()
    def set_sort_method(self, method):
        # Set 'sort' option specified in the config file
        option = 'method'
        if method == '3':
            option = 'descending'
            method = self.ui.actionDescending.isChecked()
            self.reverse_mode = str(method)
        else:
            self.search_col = int(method)
        self.config_handler.set_config_option('Sort', option, method)
        self.display_update_debounce()

    @pyqtSlot()
    def view_splash(self):
        self.splash.show()

    @pyqtSlot()
    def on_tab_changed(self):
        # Get the current and previous tabs
        current_tab_widget = self.ui.display_tabs.currentWidget()

        # Clear the result_window
        self.result_window.clear()
        self.result_window.movie_details_dialogs = []

        # Remove result_window from the previous tab's layout
        if self.previously_selected_tab is not None:
            previous_tab_layout = self.previously_selected_tab.layout()
            if previous_tab_layout is not None:
                previous_tab_layout.removeWidget(self.result_window)
                if self.toolbar_widget is not None:
                    previous_tab_layout.removeWidget(self.toolbar_widget)
                    self.toolbar_widget.hide()
                    self.toolbar_widget.deleteLater()
                    self.toolbar_widget = self.batch_operations_toolbar = None

        # Add result_window to the current tab's layout
        current_tab_layout = current_tab_widget.layout()
        if current_tab_layout is not None:
            current_tab_layout.addWidget(self.result_window)

            if self.display_mode == 'list':
                # Add the batch operations toolbar
                from ui.batch_operations_toolbar import BatchOperationsToolbar
                self.toolbar_widget = self.batch_operations_toolbar = BatchOperationsToolbar(self)
                self.toolbar_widget.setVisible(False)  # Initially hidden
                current_tab_layout.addWidget(self.toolbar_widget)
                # Connect toolbar signals to main window slots
                self.batch_operations_toolbar.removeMovie.connect(self.remove_movie)
                self.batch_operations_toolbar.clearSelection.connect(self.clear_selected_movies)

                # Set the drag-and-drop settings for the result_window (QListWidget)
                self.result_window.setDragEnabled(False)
                self.result_window.setDragDropMode(QtWidgets.QAbstractItemView.NoDragDrop)

        # Update the previously_selected_tab
        self.previously_selected_tab = current_tab_widget
        self.display_flow_debounce_timer.start()
        self.display_update_debounce()

    def display_update_debounce(self):
        # Restart the timer when a search parameter changes
        self.search_crit_debounce.start()  # Adjust the timeout (milliseconds) based on your needs
        self.ui.statusbar.showMessage(f"Searching the database...")

    def keyword_update_debounce(self):
        # Restart the timer when a search parameter changes
        self.search_keyword_debounce.start()  # Adjust the timeout (milliseconds) based on your needs

    def toggle_selected_keyword(self, item):
        keyword = item.text()
        if keyword in self.selected_keywords:
            self.selected_keywords.remove(keyword)
            self.keyword_update_debounce()  # Debounce keyword scan after removing a selected keyword
        else:
            self.ui.keywords_edit.clear()
            self.selected_keywords.append(keyword)
            self.ui.keywords.clear()
            self.ui.keywords.addItems(self.selected_keywords)  # Add selected keywords
            self.ui.keywords.selectAll()  # Select all rows
        self.display_update_debounce()

    def display_flow(self):
        if self.display_mode == 'grid':
            poster_width, poster_height = poster_dimensions(self.config_handler)
            available = self.result_window.width()
            cell_width = poster_width + 10
            row_width = max(cell_width, available // max(1, available // cell_width))
            row_height = poster_height + 110 + self.result_window.fontMetrics().height()
            self.result_window.setGridSize(QtCore.QSize(row_width, row_height))
            self.result_window.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
            self.result_window.setUniformItemSizes(True)
        elif self.display_mode == 'list':
            row_width = max(1, self.result_window.width() - 22)
            row_height = 55
            self.result_window.setGridSize(QtCore.QSize(row_width, row_height))
            self.result_window.setSelectionMode(QtWidgets.QAbstractItemView.MultiSelection)
            for index in range(self.result_window.count()):
                item = self.result_window.item(index)
                item.setSizeHint(QtCore.QSize(row_width, row_height))
            self.unselected_style = ""
            self.selected_style = "QWidget { background: palette(highlight); color: palette(highlighted-text); }"
        else:
            # Set a default view mode to 'grid' if the setting is unknown
            self.set_view(1)

    def display_update(self, param):
        if param == 'scan':
            search_criteria = self.toolbox_handler.get_search_criteria()
            filters = ", ".join(key.replace("_", " ") for key in search_criteria)
            self.active_filters.setText(f"Filters active: {filters}" if filters else "")
            self.active_filters.setToolTip(self.active_filters.text())
            keywords = self.selected_keywords
            self.current_offset = 0  # Reset the offset for a new search
            selected_tab = self.ui.display_tabs.tabText(self.ui.display_tabs.currentIndex())
            self.movie_details = (get_movies
                                  (details=search_criteria, keywords=keywords, tab=selected_tab,
                                   limit=self.load_size, offset=self.current_offset,
                                   sort_method=self.search_col, descending=self.reverse_mode, fields=self.display_mode))
            self.current_offset = self.load_size
            self.populate_result_window(self.movie_details, append=False)  # Clear existing items initially
            self.ui.statusbar.clearMessage()
        elif param == 'range':
            if self.ui.date_tabs.currentIndex() == 1:
                # Uncheck radio buttons
                self.ui.year_radio.setAutoExclusive(False)
                self.ui.year_radio.setChecked(False)
                self.ui.decade_radio.setChecked(False)
                # Disable spin boxes
                self.ui.year_edit.setEnabled(False)
                self.ui.decade_edit.setEnabled(False)
                if self.ui.year_radio.setAutoExclusive(True):
                    pass
        elif param == 'min_range':
            if self.ui.minrange_edit.value() > self.ui.maxrange_edit.value():
                self.ui.minrange_edit.setValue(self.ui.maxrange_edit.value())
        elif param == 'max_range':
            if self.ui.maxrange_edit.value() < self.ui.minrange_edit.value():
                self.ui.maxrange_edit.setValue(self.ui.minrange_edit.value())
        elif param == 'year':
            self.ui.minrange_edit.setValue(self.ui.year_edit.value())
            self.ui.maxrange_edit.setValue(self.ui.year_edit.value())
        elif param == 'decade':
            self.ui.minrange_edit.setValue(self.ui.decade_edit.value())
            self.ui.maxrange_edit.setValue(self.ui.decade_edit.value() + 9)
        elif param == 'w:0' or param == 'w:1':
            index = int(param.split(':')[1])
            self.toolbox_handler.handle_checkbox_state_change(index)
        elif param == 'keyword':
            self.ui.keywords.clear()
            self.ui.keywords.addItems(self.selected_keywords)  # Add selected keywords
            self.ui.keywords.selectAll()  # Select all rows
            keyword_value = self.ui.keywords_edit.text().strip()
            if keyword_value:
                keywords = sorted(keyword_scan(f'%{keyword_value}%'))
                selected_keywords_set = set(self.selected_keywords)
                unselected_keywords = [keyword for keyword in keywords if keyword not in selected_keywords_set]
                self.ui.keywords.addItems(unselected_keywords)  # Add unselected keywords
            pass
        elif param == 'c:0' or param == 'c:1' or param == 'c:2' or param == 'c:3' or param == 'c:4':
            index = int(param.split(':')[1])
            self.toolbox_handler.clear_section(index)
            if index == 0 or index == 4:
                self.selected_keywords.clear()
            self.display_update_debounce()
        else:
            pass

    def lazy_load_more(self):
        scroll_threshold = 600
        scroll_position = self.result_window.verticalScrollBar().value()
        scroll_load_point = int(self.result_window.verticalScrollBar().maximum())
        if (scroll_position + scroll_threshold) >= scroll_load_point:
            new_movies = get_movies(details=self.toolbox_handler.get_search_criteria(), keywords=self.selected_keywords,
                                    tab=self.ui.display_tabs.tabText(self.ui.display_tabs.currentIndex()),
                                    limit=self.load_size, offset=self.current_offset,
                                    sort_method=self.search_col, descending=self.reverse_mode, fields=self.display_mode)
            self.current_offset += self.load_size
            self.populate_result_window(new_movies, append=True)

    def populate_result_window(self, movie_details, append=False):
        if not append:
            self.result_window.clear()

        # Conditional check for grid/List view-mode
        if self.display_mode == 'grid':
            create_grid_items(movie_details, self.result_window, poster_size=poster_dimensions(self.config_handler))
        elif self.display_mode == 'list':
            create_list_items(movie_details, self.result_window, self.unselected_style)
        else:
            self.set_view(1)

    def result_select(self):
        self.selected_movies = []
        if self.batch_operations_toolbar is None:
            return
        for i in range(self.result_window.count()):
            item = self.result_window.item(i)
            widget = self.result_window.itemWidget(item)
            if widget is None or not hasattr(widget, "ui_movie_list_instance"):
                continue
            if item.isSelected():
                widget.setStyleSheet(self.selected_style)
                # movie should have the movie's id and title
                movie = (widget.movie_id, widget.ui_movie_list_instance.title.text())
                self.selected_movies.append(movie)
            else:
                widget.setStyleSheet(self.unselected_style)

        if len(self.selected_movies) >= 2:
            self.batch_operations_toolbar.update_selected_movies_list(self.selected_movies)
            self.toolbar_widget.setVisible(True)  # Initially hidden
            # Show toolbar if hidden and update the selected movies list
            pass
        else:
            self.toolbar_widget.setVisible(False)
            # Hide toolbar if showing
            pass

    @pyqtSlot(int)
    def remove_movie(self, movie_id):
        for i in range(self.result_window.count()):
            item = self.result_window.item(i)
            widget = self.result_window.itemWidget(item)
            if item.isSelected() and widget is not None and widget.movie_id == movie_id:
                item.setSelected(False)

    @pyqtSlot()
    def clear_selected_movies(self):
        self.display_update_debounce()

    def movie_item_clicked(self, args):
        movie, result_window = args
        from ui.movie_details import MovieDetailsDialog
        open_movie_dialogs = result_window.movie_details_dialogs

        for dialog in open_movie_dialogs:
            if dialog.movie_id == movie[0]:
                dialog.show()
                dialog.raise_()
                return

        movie_details_dialog = MovieDetailsDialog(movie, parent=self)
        movie_details_dialog.watched_state_changed.connect(self.update_watched_status)
        movie_details_dialog.poster_changed.connect(self.display_update_debounce)
        movie_details_dialog.show()

        # Add the dialog to the list of open dialogs
        open_movie_dialogs.append(movie_details_dialog)

    def update_watched_status(self, movie_id, is_watched):
        if self.display_mode == 'list':
            # Find the corresponding list item and update its checkbox state
            for i in range(self.result_window.count()):
                item = self.result_window.item(i)
                widget = self.result_window.itemWidget(item)
                if widget and widget.movie_id == movie_id:
                    checkbox = widget.ui_movie_list_instance.watched_status
                    with QtCore.QSignalBlocker(checkbox):
                        checkbox.setChecked(is_watched)
                    break
