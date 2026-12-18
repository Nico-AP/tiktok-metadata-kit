"""HTTP layer of the scraper. Internal: use :class:`TikTokScraper`."""

from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

import httpx

from . import config
from .exceptions import BlockedError, MediaError, RequestError


class Download(NamedTuple):
    """A finished download, still under its ``.part`` name."""

    path: Path
    size_bytes: int
    content_type: str


class HttpClient:
    """One browser-like session with TikTok.

    TikTok expects the cookies it hands out on a first visit: before the first
    request of a session, the client loads TikTok's main page once and keeps the
    cookies it sets. Media links on a video page are tied to the session that
    loaded the page, so media must be downloaded through the same client.
    """

    def __init__(self, *, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(
            headers=config.DEFAULT_HEADERS,
            timeout=httpx.Timeout(
                config.READ_TIMEOUT,
                connect=config.CONNECT_TIMEOUT,
            ),
            follow_redirects=True,
            transport=transport,
        )
        self._has_cookies = False

    def close(self) -> None:
        """Close the network connections."""
        self._http.close()

    def reset(self) -> None:
        """Forget the session's cookies; the next request fetches new ones."""
        self._http.cookies.clear()
        self._has_cookies = False

    def get_text(self, url: str) -> str:
        """Load a page or small file and return its text.

        Raises:
            BlockedError: TikTok refused the request.
            RequestError: The request failed.
        """
        self._ensure_cookies()
        response = self._send(url)
        return response.text

    def download(
        self,
        url: str,
        path: Path,
        *,
        referer: str,
        max_bytes: int | None = None,
    ) -> Download:
        """Stream a file to ``<path>.part``, deleting it if the download fails.

        The ``.part`` name marks the file as unfinished: the caller renames it
        to its final name once done with it.

        Raises:
            BlockedError: TikTok refused the request.
            RequestError: The request failed.
            MediaError: The file is larger than ``max_bytes`` or empty.
        """
        self._ensure_cookies()
        path = path.with_name(path.name + ".part")
        written = 0
        try:
            # Headers allow only ASCII, but usernames in the link may not be.
            headers = {"Referer": quote(referer, safe=":/@?=&%")}
            with self._http.stream("GET", url, headers=headers) as response:
                self._check_status(response, url)
                content_type = response.headers.get("content-type", "")
                with path.open("wb") as handle:
                    for chunk in _enforce_size_limit(
                        response.iter_bytes(config.DOWNLOAD_CHUNK_SIZE), max_bytes, url
                    ):
                        written += len(chunk)
                        handle.write(chunk)
        except httpx.HTTPError as e:
            path.unlink(missing_ok=True)
            msg = f"Download failed: {e}"
            raise RequestError(msg) from e
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        if written == 0:
            path.unlink(missing_ok=True)
            msg = f"Downloaded file is empty: {url}"
            raise MediaError(msg)
        return Download(path=path, size_bytes=written, content_type=content_type)

    def _ensure_cookies(self) -> None:
        if not self._has_cookies:
            self._send(config.MAIN_URL)
            self._has_cookies = True

    def _send(self, url: str) -> httpx.Response:
        try:
            response = self._http.get(url)
        except httpx.HTTPError as e:
            msg = f"Request failed: {e}"
            raise RequestError(msg) from e
        self._check_status(response, url)
        return response

    @staticmethod
    def _check_status(response: httpx.Response, url: str) -> None:
        """Raises if status is not success."""
        status = response.status_code
        if status in config.BLOCKED_STATUS_CODES:
            msg = f"TikTok refused the request (HTTP {status}): {url}"
            retry_after = _parse_retry_after(response.headers.get("retry-after"))
            raise BlockedError(msg, status, retry_after)
        if not response.is_success:
            msg = f"TikTok answered with HTTP {status}: {url}"
            raise RequestError(msg, status)


def _parse_retry_after(value: str | None) -> float | None:
    """Read a ``Retry-After`` header given in seconds; ignore other forms."""
    try:
        return max(float(value), 0.0) if value else None
    except ValueError:
        return None


def _enforce_size_limit(
    chunks: Iterator[bytes],
    max_bytes: int | None,
    url: str,
) -> Iterator[bytes]:
    """Guard the disk against unexpectedly large files.

    Raises :class:`MediaError` as soon as the received bytes exceed
    ``max_bytes``, so an oversized file is never fully downloaded. Counts
    bytes because ``Content-Length`` can be missing or wrong.
    """
    total = 0
    for chunk in chunks:
        total += len(chunk)
        if max_bytes is not None and total > max_bytes:
            msg = f"File is larger than {max_bytes} bytes: {url}"
            raise MediaError(msg)
        yield chunk
