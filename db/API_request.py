import requests

from config.config_handler import ConfigHandler
from config.paths import CONFIG_FILE


class MetadataError(RuntimeError):
    pass


def request_metadata(**params):
    config = ConfigHandler(CONFIG_FILE)
    server = config.get_config_option("API server", "set", default="OMDb")
    url = config.get_config_option("API url", server, default="")
    key = config.get_config_option("API keys", server, default="").strip()
    return request_at(url, key, **params)


def request_at(url, key, **params):
    if not url or not key:
        raise MetadataError("Set the OMDb URL and API key in Edit → Preferences.")

    try:
        response = requests.get(url, params={"apikey": key, **params}, timeout=(4, 10))
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.HTTPError as error:
        raise MetadataError(f"Metadata server returned HTTP {error.response.status_code}.") from None
    except requests.exceptions.Timeout:
        raise MetadataError("The metadata request timed out.") from None
    except requests.exceptions.RequestException:
        raise MetadataError("Could not read the metadata server response.") from None
    except ValueError:
        raise MetadataError("The metadata server returned invalid JSON.") from None

    if not isinstance(data, dict):
        raise MetadataError("The metadata server returned an unexpected response.")
    if data.get("Response") == "False":
        message = str(data.get("Error", "")).casefold()
        if ("not found" not in message and "incorrect imdb id" not in message
                and "too many results" not in message):
            raise MetadataError("The metadata server rejected the request. Check the API key and usage limit.")
    return data


def get_movie_data(movie):
    year = movie.get("year")
    return request_metadata(t=movie["title"], y=None if year in (None, "None") else year)


def search_movie_data(movie):
    year = movie.get("year")
    data = request_metadata(s=movie["title"], y=None if year in (None, "None") else year, page=1)
    results = data.get("Search", [])
    if not isinstance(results, list):
        raise MetadataError("The metadata server returned invalid search results.")
    return results


def get_tt_data(tt_code, long_plot):
    return request_metadata(i=tt_code, plot="full" if long_plot else None)
