"""Errors the scraper raises.

Every error derives from :class:`ScraperError`, so ``except ScraperError``
catches all of them. The subclasses say what went wrong and whether trying
again later may help.
"""


class ScraperError(Exception):
    """Base class of all scraper errors."""


class InvalidVideoError(ScraperError, ValueError):
    """The given value is neither a TikTok video ID nor a video link.

    Short links (``vm.tiktok.com/...``, ``vt.tiktok.com/...``) are not
    supported: open them in a browser and copy the full link instead.
    """


class RequestError(ScraperError):
    """TikTok could not be reached or answered with an error.

    Usually temporary (network problems, TikTok having a hiccup): the scraper
    already tried again (see :class:`RetryPolicy`), but trying later may help.

    Attributes:
        http_status: The HTTP status TikTok answered with, or ``None`` if no
            answer arrived.
    """

    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status

    @property
    def is_temporary(self) -> bool:
        """True if trying again soon may help: no answer, or a server error."""
        return self.http_status is None or self.http_status >= 500  # noqa: PLR2004


class BlockedError(RequestError):
    """TikTok refused one request (HTTP 403 or 429).

    Raised for a refused caption or media download, and for a refused page
    if pausing is turned off (``RetryPolicy(max_cooldowns=0)``). When TikTok
    keeps refusing pages despite pausing, :class:`TooManyBlocksError` is
    raised instead.

    Attributes:
        retry_after: Seconds TikTok asked to wait, if it said so.
    """

    def __init__(
        self,
        message: str,
        http_status: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message, http_status)
        self.retry_after = retry_after


class StoppedError(ScraperError):
    """The scraper gave up: going on would not help for now.

    Not about a single video, but a reason to end the run and try again
    later. The last request's error is attached as the cause. The
    subclasses say why; see :class:`RetryPolicy` for when it happens.
    """


class TooManyBlocksError(StoppedError):
    """TikTok kept refusing to serve the scraper, also after pausing.

    Wait a while (an hour or more) before continuing, and consider a longer
    ``delay``. See ``max_cooldowns`` in :class:`RetryPolicy`.
    """


class TooManyFailuresError(StoppedError):
    """Several videos in a row failed, so :meth:`TikTokScraper.get_videos` gave up.

    Usually TikTok has changed its pages or the network is down. See
    ``max_failures`` in :class:`RetryPolicy`.
    """


class PageStructureError(ScraperError):
    """The page loaded, but its data was missing or not as expected.

    Happens occasionally for single videos. If it happens for every video,
    TikTok has probably changed its pages and the scraper needs an update.
    """


class VideoUnavailableError(ScraperError):
    """TikTok says the video cannot be shown, e.g. because it was deleted.

    TikTok gives a numeric code and a short message instead of the video.
    The codes are not documented by TikTok; :attr:`reason` translates the
    ones whose meaning is known.

    Attributes:
        status_code: TikTok's code, e.g. ``10204``.
        status_msg: TikTok's message, e.g. ``"item doesn't exist"``.
        reason: ``"not_found"``, ``"private"``, ``"unavailable"`` or
            ``"unknown"``.
    """

    # What the codes mean, as far as known. 10204 was observed for videos
    # that do not exist; 10216 is how yt-dlp recognises private videos;
    # 10202, 10215 and 10217 are described as "not found" / "currently
    # unavailable" by third-party API guides.
    REASONS: dict[int, str] = {
        10202: "not_found",
        10204: "not_found",
        10215: "unavailable",
        10216: "private",
        10217: "unavailable",
    }

    def __init__(self, status_code: int, status_msg: str = "") -> None:
        self.status_code = status_code
        self.status_msg = status_msg
        self.reason = self.REASONS.get(status_code, "unknown")
        detail = f": {status_msg}" if status_msg else ""
        super().__init__(
            f"TikTok reports the video as unavailable "
            f"(code {status_code}, {self.reason}){detail}",
        )


class MediaError(ScraperError):
    """The video's media file could not be found or downloaded."""
