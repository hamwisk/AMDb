import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from PyQt5.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QMessageBox, QVBoxLayout

from config.logger import log_error, log_info
from config.paths import asset_path


def db_connect():
    return sqlite3.connect(asset_path("movies.db"))


def create_tables():
    with closing(db_connect()) as conn, conn:
        conn.execute("BEGIN")
        create_schema(conn)


def reset_tables():
    with closing(db_connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT GLOB 'sqlite_*'"
        ).fetchall()
        for (name,) in tables:
            quoted = name.replace('"', '""')
            conn.execute(f'DROP TABLE "{quoted}"')
        create_schema(conn)


def create_schema(conn):
    # SQL commands to create tables with constraints and optimizations
    sql_commands = [
        """CREATE TABLE movies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            imdb_id TEXT NOT NULL CHECK(length(imdb_id) <= 10),
            title TEXT NOT NULL,
            year INTEGER CHECK(year >= 1878),
            rated INTEGER,
            released DATE,
            runtime TEXT CHECK(length(runtime) <= 10),
            plot TEXT,
            long_plot TEXT,
            plot_toggle BOOLEAN,
            awards TEXT,
            imdb_rating INTEGER CHECK(imdb_rating >= 0 AND imdb_rating <= 100),
            rotten_tomatoes_rating INTEGER CHECK(rotten_tomatoes_rating >= 0 AND rotten_tomatoes_rating <= 100),
            metacritic_rating INTEGER CHECK(metacritic_rating >= 0 AND metacritic_rating <= 100),
            average_rating INTEGER CHECK(average_rating >= 0 AND average_rating <= 100),
            type TEXT CHECK(length(type) <= 10),
            production TEXT,
            poster_path TEXT,
            path TEXT,
            watched BOOLEAN,
            u_rate INTEGER CHECK(u_rate >= 0 AND u_rate <= 100),
            keyword_scrape_date DATE,
            last_verified DATE,
            has_parts BOOLEAN DEFAULT 0,
            FOREIGN KEY (rated) REFERENCES ratings(id)
        );""",
        """CREATE TABLE ratings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rating TEXT NOT NULL
        );""",
        """INSERT INTO ratings (rating) VALUES ('G'), ('PG'), ('PG-13'), ('R'), ('NC-17'), ('NR/UR');""",
        """CREATE TABLE alias_titles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            alias_title TEXT NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_alias_titles_movie_id ON alias_titles (movie_id);""",
        """CREATE TABLE directors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        );""",
        """CREATE TABLE writers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        );""",
        """CREATE TABLE actors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        );""",
        """CREATE TABLE movie_directors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            director_id INTEGER NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE,
            FOREIGN KEY (director_id) REFERENCES directors(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_movie_directors_movie_id ON movie_directors (movie_id);""",
        """CREATE INDEX idx_movie_directors_director_id ON movie_directors (director_id);""",
        """CREATE TABLE movie_writers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            writer_id INTEGER NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE,
            FOREIGN KEY (writer_id) REFERENCES writers(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_movie_writers_movie_id ON movie_writers (movie_id);""",
        """CREATE INDEX idx_movie_writers_writer_id ON movie_writers (writer_id);""",
        """CREATE TABLE movie_actors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            actor_id INTEGER NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE,
            FOREIGN KEY (actor_id) REFERENCES actors(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_movie_actors_movie_id ON movie_actors (movie_id);""",
        """CREATE INDEX idx_movie_actors_actor_id ON movie_actors (actor_id);""",
        """CREATE TABLE keywords (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword TEXT NOT NULL
        );""",
        """CREATE TABLE movie_parts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            file_path VARCHAR(255) NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_movie_parts_movie_id ON movie_parts (movie_id);""",
        """CREATE TABLE movie_keywords (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            keyword_id INTEGER NOT NULL,
            UNIQUE (movie_id, keyword_id),
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE,
            FOREIGN KEY (keyword_id) REFERENCES keywords(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_movie_keywords_movie_id ON movie_keywords (movie_id);""",
        """CREATE INDEX idx_movie_keywords_keyword_id ON movie_keywords (keyword_id);""",
        """CREATE TABLE languages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            language TEXT NOT NULL
        );""",
        """CREATE TABLE movie_languages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            language_id INTEGER NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE,
            FOREIGN KEY (language_id) REFERENCES languages(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_movie_languages_movie_id ON movie_languages (movie_id);""",
        """CREATE INDEX idx_movie_languages_language_id ON movie_languages (language_id);""",
        """CREATE TABLE countries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            country TEXT NOT NULL
        );""",
        """CREATE TABLE movie_countries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            country_id INTEGER NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE,
            FOREIGN KEY (country_id) REFERENCES countries(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_movie_countries_movie_id ON movie_countries (movie_id);""",
        """CREATE INDEX idx_movie_countries_country_id ON movie_countries (country_id);""",
        """CREATE TABLE genres (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            genre TEXT NOT NULL
        );""",
        """CREATE TABLE movie_genres (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL,
            genre_id INTEGER NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE,
            FOREIGN KEY (genre_id) REFERENCES genres(id) ON DELETE CASCADE
        );""",
        """CREATE INDEX idx_movie_genres_movie_id ON movie_genres (movie_id);""",
        """CREATE INDEX idx_movie_genres_genre_id ON movie_genres (genre_id);"""
    ]

    for command in sql_commands:
        conn.execute(command)


def clear_downloaded_posters():
    cache = Path(asset_path("posters"))
    if cache.is_symlink() or cache.parent.is_symlink():
        raise OSError("The poster cache is linked to another folder.")
    failures = 0
    if cache.exists():
        for entry in cache.iterdir():
            try:
                if entry.is_symlink() or not entry.is_dir():
                    entry.unlink()
                else:
                    shutil.rmtree(entry)
            except OSError as error:
                failures += 1
                log_error("Could not remove cached poster %s: %s", entry, error)
    return failures


def reset_amdb(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Reset Database")
    layout = QVBoxLayout(dialog)
    label = QLabel("Resetting will remove all movies, watched status, and personal ratings from AMDb.")
    label.setWordWrap(True)
    layout.addWidget(label)
    posters = QCheckBox("Also clear downloaded posters")
    layout.addWidget(posters)

    buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
    confirm = buttons.addButton("Reset Database", QDialogButtonBox.DestructiveRole)
    confirm.clicked.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    buttons.button(QDialogButtonBox.Cancel).setDefault(True)
    buttons.button(QDialogButtonBox.Cancel).setFocus()
    layout.addWidget(buttons)
    accepted = dialog.exec_() == QDialog.Accepted
    clear_posters = posters.isChecked()
    dialog.deleteLater()
    if not accepted:
        return False

    config = getattr(parent, "config_handler", None)
    if config and config.get_config_option("Backup", "before_replace", "False") == "True":
        from db.impex import automatic_backup
        if not automatic_backup(parent):
            return False

    try:
        reset_tables()
    except sqlite3.Error:
        log_error("Could not reset the AMDb database", exc_info=True)
        QMessageBox.warning(parent, "Database reset failed", "AMDb could not reset the database. See the AMDb log.")
        return False

    log_info("AMDb database reset")
    if clear_posters:
        try:
            failures = clear_downloaded_posters()
        except OSError:
            log_error("Could not clear the AMDb poster cache", exc_info=True)
            failures = 1
        if failures:
            QMessageBox.warning(parent, "Poster cleanup incomplete",
                                "The database was reset, but some downloaded posters could not be cleared. See the AMDb log.")
        else:
            log_info("AMDb downloaded posters cleared")
    return True
