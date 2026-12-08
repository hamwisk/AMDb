import os
import subprocess
import tempfile

from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QMessageBox

from config.config_handler import ConfigHandler
from config.paths import CONFIG_FILE
from db.database_operations import get_movie_parts


def play_movie(parent, movie_id, path, multipart):
    playlist_path = None
    try:
        if not path or not os.path.isfile(path):
            raise OSError("The movie file could not be found.")
        if multipart:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, suffix=".m3u") as playlist:
                playlist_path = playlist.name
                for part in (path, *get_movie_parts(movie_id)):
                    playlist.write(f"{os.path.abspath(part)}\n")
            path = playlist_path

        config = ConfigHandler(CONFIG_FILE)
        player = config.get_config_option("Playback", "player", "")
        if player:
            subprocess.Popen([player, os.path.abspath(path)])
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(path))):
            raise OSError("The desktop could not open this file.")
    except OSError as error:
        if playlist_path:
            try:
                os.unlink(playlist_path)
            except OSError:
                pass
        QMessageBox.warning(parent, "Could not play movie", str(error))
