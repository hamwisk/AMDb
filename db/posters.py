from io import BytesIO
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from PIL import Image, ImageOps

from config.logger import log_warning
from config.paths import asset_path


MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_IMAGE_PIXELS = 30_000_000


class PosterError(ValueError):
    pass


def read_poster(source):
    if isinstance(source, Path):
        try:
            with source.open("rb") as file:
                data = file.read(MAX_IMAGE_BYTES + 1)
        except OSError:
            raise PosterError("Could not read the selected image file.") from None
    elif isinstance(source, bytes):
        data = source
    else:
        data = download_poster(source)

    if len(data) > MAX_IMAGE_BYTES:
        raise PosterError("The poster image must be under 16 MB.")

    try:
        with Image.open(BytesIO(data)) as original, BytesIO() as preview:
            if original.width * original.height > MAX_IMAGE_PIXELS:
                raise PosterError("The poster image has too many pixels.")
            image = ImageOps.exif_transpose(original).convert("RGBA")
            image.thumbnail((600, 910), Image.Resampling.LANCZOS)
            image.save(preview, format="PNG")
            return preview.getvalue()
    except PosterError:
        raise
    except (OSError, ValueError, Image.DecompressionBombError):
        raise PosterError("Could not read an image. If you used a link, use the direct image URL.") from None


def download_poster(url):
    try:
        address = urlsplit(url)
        valid_link = address.scheme in ("https", "http") and address.hostname and address.username is None
    except ValueError:
        valid_link = False
    if not valid_link:
        raise PosterError("Use a direct HTTP or HTTPS image link.")

    chunks = bytearray()
    deadline = monotonic() + 15
    try:
        with requests.get(url, timeout=(3, 5), stream=True) as response:
            response.raise_for_status()
            if response.headers.get("Content-Type", "").lower().startswith("text/html"):
                raise PosterError("This link opens a web page. Use the direct image URL or save the image to a file.")
            for chunk in response.iter_content(chunk_size=65536):
                if monotonic() > deadline:
                    raise PosterError("The poster download took too long.")
                chunks.extend(chunk)
                if len(chunks) > MAX_IMAGE_BYTES:
                    raise PosterError("The poster image must be under 16 MB.")
    except requests.exceptions.HTTPError as error:
        raise PosterError(f"The image server returned HTTP {error.response.status_code}.") from None
    except requests.RequestException:
        raise PosterError("Could not download the poster image.") from None
    return bytes(chunks)


def poster_image(url, title=None):
    if not isinstance(url, str) or url.strip().upper() in ("", "N/A"):
        if title:
            log_warning("No poster URL supplied for %s", title)
        return b""
    try:
        return read_poster(url.strip())
    except PosterError as error:
        if title:
            log_warning("Poster unavailable for %s: %s", title, error)
        return b""


def save_poster(data):
    path = Path(asset_path(f"posters/{uuid4().hex}.png"))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError:
        remove_cached_poster(path)
        raise
    return str(path)


def remove_cached_poster(path):
    if not path:
        return
    path = Path(path)
    try:
        if path.parent.resolve() == Path(asset_path("posters")).resolve():
            path.unlink(missing_ok=True)
    except OSError as error:
        log_warning("Could not remove unused poster %s: %s", path, error)
