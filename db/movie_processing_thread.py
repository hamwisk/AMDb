from unicodedata import normalize

from PyQt5.QtCore import QThread, pyqtSignal

from config.logger import log_error, log_info, log_warning
from db.API_request import MetadataError, get_movie_data, get_tt_data, search_movie_data
from db.database_operations import DuplicateMoviePath, add_new_movie, movie_dupe_check
from db.posters import poster_image, remove_cached_poster, save_poster


def process_meta_data(movie, movie_data, *, missing_posters=None):
    if (movie_data.get("Response") != "True" or not movie_data.get("Title")
            or not movie_data.get("imdbID")):
        raise MetadataError("No matching movie metadata was returned.")

    paths = [path.strip() for path in movie["path"].split("|#|")]
    path, *parts = sorted(paths) if len(paths) > 1 else paths
    if not path or any(not part for part in parts):
        raise ValueError("A movie path is missing.")

    poster_path = ""
    image_data = poster_image(movie_data.get("Poster"), movie_data["Title"])
    if image_data:
        try:
            poster_path = save_poster(image_data)
        except OSError as error:
            log_warning("Could not save poster for %s: %s", movie_data["Title"], error)

    try:
        movie_id = add_new_movie(movie_data, poster_path, path, parts)
    except Exception:
        remove_cached_poster(poster_path)
        raise
    if missing_posters is not None and not poster_path:
        missing_posters.append((movie_id, movie_data["Title"], movie_data.get("Year")))
    return movie_id


def normalized_title(title):
    return " ".join(normalize("NFC", title).casefold().split())


def nearby_movie_matches(movie):
    year = str(movie.get("year", ""))
    if not (len(year) == 4 and year.isascii() and year.isdecimal() and int(year) >= 1878):
        return []

    title = normalized_title(movie["title"])
    matches = {}
    for nearby_year in (int(year) + 1, int(year) - 1):
        if nearby_year < 1878 or nearby_year > 9999:
            continue
        metadata = get_movie_data({**movie, "year": nearby_year})
        if (metadata.get("Response") == "True" and metadata.get("imdbID")
                and metadata.get("Type") == "movie" and str(metadata.get("Year")) == str(nearby_year)
                and normalized_title(str(metadata.get("Title", ""))) == title):
            matches.setdefault(metadata["imdbID"], metadata)
    return list(matches.values())


class MovieProcessingThread(QThread):
    progress = pyqtSignal(int)
    poster_missing = pyqtSignal()

    def __init__(self, movies, request_type, parent=None):
        super().__init__(parent)
        self.movies = movies
        self.request_type = request_type
        self.search_results = []
        self.missing_posters = []
        self.failures = []
        self.added = 0
        self.skipped = 0

    def run(self):
        for index, movie in enumerate(self.movies, 1):
            try:
                self.process_movie(movie)
            except DuplicateMoviePath:
                self.skipped += 1
            except MetadataError as error:
                self.record_failure(movie, str(error))
            except Exception:
                log_error("Unexpected failure adding %s", movie["path"], exc_info=True)
                self.record_failure(movie, "Could not save this movie. See the log for details.")
            self.progress.emit(100 * index // len(self.movies))

    def record_failure(self, movie, reason):
        self.failures.append(reason)
        log_warning("Import failed for %s: %s", movie["path"], reason)

    def process_movie(self, movie):
        if self.request_type == "selected":
            self.save_movie(movie, get_tt_data(movie["imdb_id"], 0))
            return

        nearby = []
        if self.request_type != "search":
            movie_data = get_movie_data(movie)
            if movie_data.get("Response") == "True":
                if self.save_if_new(movie, movie_data):
                    return
            elif (movie_data.get("Response") == "False"
                    and "not found" in str(movie_data.get("Error", "")).casefold()):
                nearby = nearby_movie_matches(movie)
                if len(nearby) == 1 and self.save_if_new(movie, nearby[0]):
                    log_info("Matched %s using nearby year %s (filename year %s)",
                             nearby[0]["Title"], nearby[0]["Year"], movie["year"])
                    return

        results = nearby or search_movie_data(movie)
        options = [
            {"imdb_id": result["imdbID"], "title": result["Title"], "year": result.get("Year"),
             "poster": poster_image(result.get("Poster")), "path": movie["path"]}
            for result in results
            if isinstance(result, dict) and result.get("Type") in ("movie", "series", "episode")
            and result.get("imdbID") and result.get("Title")
        ]
        self.search_results.append({"options": options, "path": movie["path"]})

    def save_if_new(self, movie, metadata):
        details = {"title": metadata["Title"], "year": metadata["Year"]}
        if movie_dupe_check(details):
            return False
        self.save_movie(movie, metadata)
        return True

    def save_movie(self, movie, metadata):
        before = len(self.missing_posters)
        process_meta_data(movie, metadata, missing_posters=self.missing_posters)
        if len(self.missing_posters) > before:
            self.poster_missing.emit()
        self.added += 1
