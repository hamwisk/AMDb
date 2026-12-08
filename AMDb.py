import configparser
import os
import sqlite3
import sys
from pathlib import Path

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox

from config.config_handler import ConfigHandler
from config.logger import log_error, log_info, log_warning, setup_logging
from config.paths import CONFIG_FILE, LOG_PATH, asset_path
from db.make_new import create_tables
from ui.appearance import apply_appearance
from ui.mainwindow import MainApp
from ui.splash import Splash


VERSION_NUMBER = "5.5"
DATABASE_VERSION = "5.1"

DEFAULT_CONFIG = {
    "Database": {"version": DATABASE_VERSION},
    "Display": {"display_mode": "grid"},
    "Sort": {"method": "0", "descending": "False"},
    "Movie": {"movie_extensions": "mkv, mp4, avi, mov, m4v, webm, mpg, mpeg, wmv"},
    "API server": {"options": "OMDb", "set": "OMDb", "r_type": "get"},
    "API url": {"OMDb": "https://www.omdbapi.com/"},
    "API keys": {"OMDb": ""},
}


def initialize_profile():
    for path in (Path(CONFIG_FILE).parent, Path(LOG_PATH).parent, Path(asset_path("posters"))):
        path.mkdir(parents=True, exist_ok=True)
    setup_logging(LOG_PATH)
    config = ConfigHandler(CONFIG_FILE)
    changed = False
    for section, options in DEFAULT_CONFIG.items():
        if not config.config.has_section(section):
            config.config.add_section(section)
        for option, value in options.items():
            if not config.config.has_option(section, option):
                config.config.set(section, option, value)
                changed = True
    if changed:
        config.save_config()

    database = Path(asset_path("movies.db"))
    if not database.exists() or database.stat().st_size == 0:
        create_tables()
    else:
        connection = sqlite3.connect(database)
        try:
            connection.execute("SELECT id FROM movies LIMIT 0")
        finally:
            connection.close()
    if config.get_config_option("Database", "version") != DATABASE_VERSION:
        log_warning("Database version differs from the supported database format")
    return config


def main():
    smoke_test = "--smoke-test" in sys.argv and bool(os.environ.get("AMDB_PROFILE_DIR"))
    app = QApplication(sys.argv)
    try:
        config = initialize_profile()
    except (OSError, sqlite3.Error, configparser.Error) as error:
        log_error("AMDb startup failed: %s", error, exc_info=True)
        QMessageBox.critical(None, "AMDb could not start", str(error))
        return 1

    apply_appearance(config)
    log_info("Starting AMDb %s", VERSION_NUMBER)
    splash_time = int(config.get_config_option("Display", "splash_time", default=5000))
    splash = Splash(version_number=VERSION_NUMBER)
    if Path(asset_path("splash.png")).is_file():
        splash.show()
        QTimer.singleShot(splash_time, splash.close)
    main_window = MainApp(config, splash)
    main_window.setWindowTitle(f"AMDb {VERSION_NUMBER}")
    main_window.show()
    if smoke_test:
        def finish_smoke_test():
            if main_window.isVisible() and main_window.result_window.isVisible():
                log_info("Packaged startup check passed")
                app.exit(0)
            else:
                app.exit(1)

        QTimer.singleShot(500, finish_smoke_test)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
