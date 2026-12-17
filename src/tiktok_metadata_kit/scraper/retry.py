"""When the scraper tries again, pauses or gives up."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    """Policy when the scraper tries again, pauses or gives up.

    The defaults suit most uses; pass your own to :class:`TikTokScraper` as
    ``retry`` to change them. The scraper tells three kinds of issues apart:

    * **A video cannot be shown** (deleted, private, ...): that is TikTok's
      answer, not a failure. Never retried.
    * **A request fails** (network issue, TikTok answering with a server
      error): tried again after a short wait, up to ``retries`` times.
    * **TikTok refuses to serve the scraper** (HTTP 403 or 429): the scraper
      gets fresh cookies and pauses before trying again. Each pause in a row
      is twice as long as the one before. After ``max_cooldowns`` pauses in
      a row it gives up with :class:`TooManyBlocksError`.

    Attributes:
        retries: How often a failed request is tried again.
        retry_wait: Seconds before the first retry; doubled for each further
            retry.
        cooldown: Seconds of the first pause after TikTok refused a page;
            doubled for each further pause in a row.
        max_cooldown: The longest pause in seconds, also if TikTok asks for
            a longer one.
        max_cooldowns: Pauses in a row after which the scraper gives up.
            ``0`` gives up as soon as TikTok refuses a page, e.g. to handle
            pauses yourself.
        max_failures: Videos in a row that may fail in
            :meth:`TikTokScraper.get_videos` before it gives up with
            :class:`TooManyFailuresError`; ``None`` never gives up. Videos
            that cannot be shown and invalid links do not count.
    """

    retries: int = 2
    retry_wait: float = 2.0
    cooldown: float = 60.0
    max_cooldown: float = 600.0
    max_cooldowns: int = 3
    max_failures: int | None = 5

    def __post_init__(self) -> None:
        for name in ("retries", "retry_wait", "cooldown", "max_cooldown"):
            if getattr(self, name) < 0:
                msg = f"{name} must not be negative"
                raise ValueError(msg)
        if self.max_cooldowns < 0:
            msg = "max_cooldowns must not be negative"
            raise ValueError(msg)
        if self.max_failures is not None and self.max_failures < 1:
            msg = "max_failures must be at least 1, or None"
            raise ValueError(msg)

    def retry_delay(self, retry: int) -> float:
        """Seconds to wait before retry number ``retry`` (counted from 0)."""
        return self.retry_wait * 2**retry

    def cooldown_delay(self, pause: int, retry_after: float | None = None) -> float:
        """Seconds of pause number ``pause`` in a row (counted from 0).

        ``retry_after`` is how long TikTok asked to wait, if it said so.
        """
        delay = max(self.cooldown * 2**pause, retry_after or 0.0)
        return min(delay, self.max_cooldown)
