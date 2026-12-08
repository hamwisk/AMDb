import os
import shutil
import subprocess
import sys

from PyQt5.QtWidgets import QFileDialog, QMessageBox

from config.logger import log_warning


def pick_start_directory(config, key):
    directory = config.get_config_option("Folders", key, "")
    return os.path.join(directory if os.path.isdir(directory) else os.path.expanduser("~"), "")


def choose_folder(parent, title, initial_path=None):
    if initial_path is None:
        initial_path = os.path.join(os.path.expanduser("~"), "")
    selected = desktop_selection(title, initial_path, options=("--directory",))
    if selected is None:
        return QFileDialog.getExistingDirectory(parent, title, initial_path)
    return selected


def choose_file(parent, title, initial_path="", filters=(), *, save=False):
    mode_options = ("--save",) if save else ()
    selected = desktop_selection(title, initial_path, options=mode_options, filters=filters)
    if selected is None:
        picker = QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
        qt_filters = ";;".join(f"{name} ({patterns})" for name, patterns in filters)
        return picker(parent, title, initial_path, qt_filters)[0]

    if save and selected and os.path.lexists(selected):
        if QMessageBox.question(
            parent, "Replace existing file?",
            f"{os.path.basename(selected)} already exists. Replace it?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return ""
    return selected


def desktop_selection(title, initial_path, *, options, filters=()):
    """Return None if the desktop picker is unavailable, or an empty string on cancel."""
    chooser = shutil.which("zenity") if sys.platform.startswith("linux") else None
    if chooser is None:
        return None

    arguments = [chooser, "--file-selection", *options, f"--title={title}"]
    if initial_path:
        arguments.append(f"--filename={initial_path}")
    arguments.extend(f"--file-filter={name} | {patterns}" for name, patterns in filters)

    try:
        result = subprocess.run(arguments, capture_output=True, text=True)
    except (OSError, UnicodeError) as error:
        log_warning("Could not run the desktop file picker: %s", error)
        return None

    if result.returncode == 0:
        return result.stdout.removesuffix("\n")
    if result.returncode == 1:
        return ""
    log_warning("Desktop file picker exited with status %s: %s", result.returncode, result.stderr.strip())
    return None
