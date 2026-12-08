import configparser
import os
import shutil
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt5.QtWidgets import QMessageBox

from config.paths import CONFIG_FILE, asset_path
from config.logger import log_info, log_warning
from db.database_operations import update_poster_paths
from ui.file_picker import choose_file, pick_start_directory


BACKUP_FILTERS = (("Backup Files", "*.backup"), ("All Files", "*"))
RECOVERY_DIR = Path(CONFIG_FILE).parent / "recovery"


def backup_name():
    return f"AMDb_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.backup"


def write_backup(config, destination):
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as work:
        snapshot = Path(work) / "movies.db"
        archive = Path(work) / "archive.backup"
        with closing(sqlite3.connect(asset_path("movies.db"))) as source, closing(sqlite3.connect(snapshot)) as target:
            source.backup(target)
        posters = Path(asset_path("posters"))
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as backup:
            backup.write(snapshot, "movies.db")
            backup.writestr("posters/", "")
            for item in posters.rglob("*"):
                if item.is_file() and not item.is_symlink():
                    backup.write(item, Path("posters") / item.relative_to(posters))
            version = config.get_config_option("Database", "version")
            backup.writestr("config.ini", f"[Database]\nversion = {version}\n")
        os.replace(archive, destination)
    try:
        config.set_config_option("Backup", "last_backup", str(destination))
    except OSError as error:
        log_warning("Could not remember backup location: %s", error)
    log_info("Database backup completed: %s", destination)


def export_db(parent):
    config = parent.config_handler
    suggested = Path(pick_start_directory(config, "backup_folder")) / backup_name()
    filename = choose_file(parent, "Save Backup File", str(suggested), BACKUP_FILTERS, save=True)
    if not filename:
        return False
    try:
        write_backup(config, filename)
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as error:
        QMessageBox.warning(parent, "Backup Failed", str(error))
        return False
    remember_backup_folder(config, filename)
    QMessageBox.information(parent, "Backup Completed", f"Backup file saved to:\n{filename}")
    return True


def remember_backup_folder(config, filename):
    try:
        config.set_config_option("Folders", "backup_folder", str(Path(filename).resolve().parent))
    except OSError as error:
        log_warning("Could not remember backup folder: %s", error)


def automatic_backup(parent):
    try:
        RECOVERY_DIR.mkdir(parents=True, exist_ok=True)
        write_backup(parent.config_handler, RECOVERY_DIR / backup_name())
        return True
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as error:
        QMessageBox.warning(parent, "Recovery backup failed", str(error))
        return False


def import_db(parent):
    config = parent.config_handler
    filename = choose_file(parent, "Select Backup File", pick_start_directory(config, "backup_folder"), BACKUP_FILTERS)
    if not filename:
        return False
    try:
        with TemporaryDirectory() as work:
            folder = Path(work)
            with zipfile.ZipFile(filename) as backup:
                backup.extractall(folder)
            imported_config = configparser.ConfigParser()
            imported_config.read(folder / "config.ini")
            version = imported_config.get("Database", "version", fallback="")
            if version != config.get_config_option("Database", "version"):
                raise ValueError(f"Incompatible backup version ({version or 'unknown'}).")

            imported_db = folder / "movies.db"
            with closing(sqlite3.connect(imported_db.as_uri() + "?mode=ro", uri=True)) as source:
                source.execute("SELECT id FROM movies LIMIT 0")
                auto = config.get_config_option("Backup", "before_replace", "False") == "True"
                if auto:
                    answer = QMessageBox.question(
                        parent, "Replace catalogue?",
                        "AMDb will create a recovery backup before replacing the current catalogue and posters.",
                        QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel,
                    )
                    if answer != QMessageBox.Yes or not automatic_backup(parent):
                        return False
                else:
                    answer = QMessageBox.warning(
                        parent, "Warning",
                        "Importing will overwrite your current database and posters. Back up your existing data first?",
                        QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes,
                    )
                    if answer == QMessageBox.Cancel or (answer == QMessageBox.Yes and not export_db(parent)):
                        return False

                restore_catalogue(source, folder / "posters")
            update_poster_paths()
        remember_backup_folder(config, filename)
        log_info("Database import completed: %s", filename)
        QMessageBox.information(parent, "Import Successful", "Database import completed successfully.", QMessageBox.Ok)
        return True
    except (OSError, sqlite3.Error, zipfile.BadZipFile, configparser.Error, ValueError) as error:
        log_warning("Database import failed: %s", error)
        QMessageBox.critical(parent, "Import Failed", str(error), QMessageBox.Ok)
        return False


def restore_catalogue(source, imported_posters):
    posters = Path(asset_path("posters"))
    with TemporaryDirectory(dir=posters.parent) as work:
        new_posters = Path(work) / "new"
        old_posters = Path(work) / "old"
        if imported_posters.is_dir():
            shutil.copytree(imported_posters, new_posters)
        else:
            new_posters.mkdir()
        if posters.exists():
            posters.rename(old_posters)
        try:
            new_posters.rename(posters)
            with closing(sqlite3.connect(asset_path("movies.db"))) as target:
                source.backup(target)
        except (OSError, sqlite3.Error):
            if posters.exists():
                posters.rename(new_posters)
            if old_posters.exists():
                old_posters.rename(posters)
            raise
