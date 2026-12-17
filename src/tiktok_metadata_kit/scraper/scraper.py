"""The scraper: get videos, captions and media from tiktok.com."""

import json
import logging
import random
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Self, TypeVar

import httpx

from . import config, media
from .client import HttpClient
from .exceptions import (
    BlockedError,
    InvalidVideoError,
    MediaError,
    RequestError,
    ScraperError,
    StoppedError,
    TooManyBlocksError,
    TooManyFailuresError,
    VideoUnavailableError,
)
from .models import (
    Caption,
    MediaSource,
    SavedFile,
    SavedMedia,
    Video,
    VideoResult,
)
from .parsers import extract_item_struct, find_original_caption, parse_video_id
from .retry import RetryPolicy

logger = logging.getLogger(__name__)

T = TypeVar("T")


class TikTokScraper:
    """Gets public video data from tiktok.com, without an account.

    Example::

        from tiktok_metadata_kit.scraper import TikTokScraper

        with TikTokScraper() as scraper:
            video = scraper.get_video("https://www.tiktok.com/@user/video/7470493179767344430")
            print(video.description, video.stats.views)

            caption = scraper.get_caption(video)      # transcript, if any
            saved = scraper.download_media(video, "downloads")

    The scraper paces itself: page requests start ``delay`` seconds apart on
    average. Downloads of captions and media are not paced; they go to
    TikTok's file servers, not to the pages.

    Failed requests are tried again, and if TikTok refuses to serve the
    scraper, it pauses before trying again; :class:`RetryPolicy` describes
    when it gives up. Pauses are reported through Python's ``logging``
    (logger ``tiktok_metadata_kit.scraper``).

    Use it in a ``with`` block (or call :meth:`close` when done) so its
    connections are closed.
    """

    def __init__(
        self,
        *,
        delay: float = config.DEFAULT_DELAY,
        jitter: float = config.DEFAULT_JITTER,
        retry: RetryPolicy | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Create a scraper.

        Args:
            delay: Average seconds between the starts of two page requests.
                Time spent on other work in between counts towards it.
            jitter: How much each pause varies at random, as a fraction of
                ``delay`` (0.3 = up to 30% shorter or longer), so requests
                do not arrive in a perfectly regular rhythm. ``0`` turns it
                off.
            retry: When to try again, pause or give up; see
                :class:`RetryPolicy`. ``None`` uses the defaults.
            transport: For tests: an ``httpx`` transport to use instead of
                the network, e.g. :class:`httpx.MockTransport`.
        """
        if delay < 0:
            msg = "delay must not be negative"
            raise ValueError(msg)
        if not 0 <= jitter < 1:
            msg = "jitter must be at least 0 and less than 1"
            raise ValueError(msg)
        self.delay = delay
        self.jitter = jitter
        self.retry = retry or RetryPolicy()
        self._client = HttpClient(transport=transport)
        self._sleep: Callable[[float], None] = time.sleep
        self._clock: Callable[[], float] = time.monotonic
        # When the next page request may start, as a time.monotonic() value.
        # 0.0 lets the first request go out immediately.
        self._next_page_at = 0.0
        # Pauses in a row because TikTok refused pages; reset by a page that
        # loads.
        self._cooldowns_in_row = 0

    def close(self) -> None:
        """Close the scraper's connections."""
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # --- Videos ---

    def get_video(self, video: int | str) -> Video:
        """Get one video.

        Args:
            video: The video's ID or link.

        Returns:
            The video.

        Raises:
            InvalidVideoError: ``video`` is not an ID or a video link.
            VideoUnavailableError: TikTok says the video cannot be shown
                (deleted, private, ...); see its ``reason``.
            TooManyBlocksError: TikTok kept refusing to serve the scraper,
                also after pausing.
            BlockedError: TikTok refused the page and pausing is turned off.
            RequestError: TikTok could not be reached.
            PageStructureError: The page did not contain the video's data.
        """
        video_id = parse_video_id(video)
        page = self._load_page(config.VIDEO_URL.format(id=video_id))
        return Video.from_raw(extract_item_struct(page))

    def get_videos(self, videos: Iterable[int | str]) -> Iterator[VideoResult]:
        """Get several videos, one result per video, in the given order.

        A video that cannot be loaded does not stop the others: its result
        says so instead. Check ``result.ok`` to see whether a video worked,
        and ``result.status`` and ``result.error`` to see why not. Results
        arrive one by one as the videos are loaded.

        It stops early, with an error, in two cases: TikTok keeps refusing
        to serve the scraper even after pausing, or several videos in a row
        fail (five by default). Both are set in :class:`RetryPolicy`. All
        results up to that point have arrived by then.

        Example::

            for result in scraper.get_videos(["7470493179767344430", "..."]):
                if result.ok:
                    print(result.video.description)
                else:
                    print(result.input, result.status, result.error)

        Raises:
            TooManyBlocksError: TikTok kept refusing to serve the scraper,
                also after pausing.
            TooManyFailuresError: Too many videos in a row failed; see
                ``max_failures`` in :class:`RetryPolicy`.
            BlockedError: TikTok refused a page and pausing is turned off.
        """
        max_failures = self.retry.max_failures
        failures_in_row = 0
        last_failure: ScraperError | None = None

        for item in videos:
            if max_failures is not None and failures_in_row >= max_failures:
                msg = (
                    f"Stopped after {failures_in_row} videos in a row failed. "
                    f"The last error: {last_failure}"
                )
                raise TooManyFailuresError(msg) from last_failure

            result = self._result_for(item)

            # Invalid links are skipped: no request was made for them.
            if result.video_id is not None:
                if result.status == "failed":
                    failures_in_row += 1
                    last_failure = result.error
                else:
                    failures_in_row = 0

            yield result

    def _result_for(self, item: int | str) -> VideoResult:
        """Get one video as a result; reasons to stop the run are raised."""
        try:
            video_id = parse_video_id(item)
        except InvalidVideoError as e:
            return VideoResult(input=item, video_id=None, status="failed", error=e)
        try:
            video = self.get_video(video_id)
        except VideoUnavailableError as e:
            return VideoResult(
                input=item, video_id=video_id, status="unavailable", error=e
            )
        except (StoppedError, BlockedError):
            raise
        except ScraperError as e:
            return VideoResult(input=item, video_id=video_id, status="failed", error=e)
        return VideoResult(input=item, video_id=video_id, status="ok", video=video)

    # --- Captions ---

    def get_caption(self, video: Video) -> Caption | None:
        """Download a video's caption in the language spoken in the video.

        Do this soon after getting the video: the caption's link expires.

        Returns:
            The caption, or ``None`` if the video has none (no request is
            made then; see ``video.has_caption``).

        Raises:
            BlockedError: TikTok refused the download.
            RequestError: The caption could not be downloaded.
        """
        entry = find_original_caption(video.raw)
        if entry is None:
            return None
        url = entry["url"]
        vtt = self._with_retries(
            lambda: self._client.get_text(url), f"Caption of video {video.id}"
        )
        return Caption(
            language=entry.get("language") or "",
            is_auto_generated=entry.get("isAutoGen"),
            vtt=vtt,
        )

    # --- Media ---

    def list_media(self, video: Video) -> list[MediaSource]:
        """All media files TikTok offers for a video.

        For a video: its streams (several qualities and codecs, with and
        without watermark). For a slideshow: its images in order, then its
        music. Pass one of them to :meth:`download_media` as ``source`` to
        choose a stream yourself.
        """
        if video.is_slideshow:
            return media.slideshow_sources(video.raw)
        return media.video_sources(video.raw)

    def download_media(  # noqa: PLR0913 (options are keyword-only, with defaults)
        self,
        video: Video,
        folder: str | Path,
        *,
        watermark: bool = False,
        source: MediaSource | None = None,
        max_bytes: int | None = None,
        metadata: bool = False,
    ) -> SavedMedia:
        """Save a video's media files in a folder.

        * A video is saved as ``<folder>/<video id>.mp4``.
        * A slideshow is saved in its own folder,
          ``<folder>/<video id>/``: its images as ``<video id>_01.jpg``,
          ``<video id>_02.jpg``, ... (in TikTok's format and size) and its
          music as ``<video id>_audio.mp3``.

        Existing files of the same name are replaced. Download soon after
        getting the video: the links expire, and they only work with the
        scraper that loaded the video. For the same reason, a refused
        download raises right away instead of pausing.

        Args:
            video: The video, from :meth:`get_video`.
            folder: Where to save the files; created if missing.
            watermark: Save TikTok's download file, which carries a
                watermark, instead of the clean stream. Ignored for
                slideshows, which have no watermarked files.
            source: A specific stream from ``list_media(video)`` to save
                instead of the automatic choice. Videos only.
            max_bytes: Give up on any file larger than this.
            metadata: Also save the video's data as ``<video id>.json``
                next to the media (inside the folder for a slideshow): its
                fields, the saved files and TikTok's complete video data.
                Written last, so it only exists if all media was saved.

        Returns:
            What was saved: the paths, sizes and which of TikTok's offers
            each file came from.

        Raises:
            ValueError: ``source`` was given for a slideshow, or is not one
                of this video's streams.
            MediaError: TikTok offers no suitable file, or a file is too
                large or empty.
            BlockedError: TikTok refused a download.
            RequestError: A download failed.
        """
        if video.is_slideshow and source is not None:
            msg = "source applies to videos, not to slideshows."
            raise ValueError(msg)

        streams = [] if video.is_slideshow else media.video_sources(video.raw)
        if source is not None and source not in streams:
            msg = (
                f"source is not one of the streams of video {video.id}; "
                "pick it from list_media() of the same video."
            )
            raise ValueError(msg)

        target = Path(folder)
        target.mkdir(parents=True, exist_ok=True)
        if video.is_slideshow:
            target /= video.id
            files = self._save_slideshow(video, target, max_bytes)
        else:
            chosen = source or media.choose_video_source(streams, watermark=watermark)
            files = [self._save(chosen, video, target / video.id, max_bytes)]

        metadata_file = None
        if metadata:
            metadata_file = _write_metadata(video, files, target / f"{video.id}.json")
        return SavedMedia(
            video_id=video.id,
            is_slideshow=video.is_slideshow,
            files=files,
            metadata_file=metadata_file,
        )

    def _save_slideshow(
        self,
        video: Video,
        folder: Path,
        max_bytes: int | None,
    ) -> list[SavedFile]:
        sources = media.slideshow_sources(video.raw)
        if not any(source.kind == "image" for source in sources):
            msg = f"TikTok offers no images for slideshow {video.id}."
            raise MediaError(msg)

        folder.mkdir(parents=True, exist_ok=True)
        files: list[SavedFile] = []
        number = 0
        for source in sources:
            if source.kind == "image":
                number += 1
                stem = f"{video.id}_{number:02d}"
            else:
                stem = f"{video.id}_audio"
            files.append(self._save(source, video, folder / stem, max_bytes))
        return files

    def _save(
        self,
        source: MediaSource,
        video: Video,
        stem: Path,
        max_bytes: int | None,
    ) -> SavedFile:
        """Download ``source`` to ``stem`` plus the extension its type calls for."""
        download = self._with_retries(
            lambda: self._client.download(
                source.url,
                stem,
                referer=video.url,
                max_bytes=max_bytes,
            ),
            f"Download for video {video.id}",
        )
        path = stem.with_name(
            stem.name + media.file_extension(source.kind, download.content_type)
        )
        download.path.replace(path)
        return SavedFile(
            path=path, kind=source.kind, size_bytes=download.size_bytes, source=source
        )

    # --- Retries and pacing ---

    def _load_page(self, url: str) -> str:
        """Load a page, pausing while TikTok refuses as ``retry`` allows."""
        while True:
            try:
                page = self._with_retries(lambda: self._paced_get(url), url)
            except BlockedError as e:
                self._cool_down(e)
                continue
            self._cooldowns_in_row = 0
            return page

    def _paced_get(self, url: str) -> str:
        self._pace()
        return self._client.get_text(url)

    def _cool_down(self, error: BlockedError) -> None:
        """Pause after TikTok refused a page, or raise if paused enough."""
        policy = self.retry
        pauses = self._cooldowns_in_row
        if pauses >= policy.max_cooldowns:
            if not pauses:
                raise error
            msg = (
                f"TikTok keeps refusing requests, also after {pauses} pause(s). "
                "Wait an hour or more, then try again, perhaps with a longer delay."
            )
            raise TooManyBlocksError(msg) from error

        wait = policy.cooldown_delay(pauses, error.retry_after)
        logger.warning(
            "TikTok refused the request; pausing %s before trying again "
            "(pause %d of at most %d).",
            _duration(wait),
            pauses + 1,
            policy.max_cooldowns,
        )
        self._cooldowns_in_row += 1
        self._client.reset()
        self._sleep(wait)

    def _with_retries(self, action: Callable[[], T], what: str) -> T:
        """Run ``action``, trying again after temporary request errors."""
        retry = 0
        while True:
            try:
                return action()
            except RequestError as e:
                if not e.is_temporary or retry >= self.retry.retries:
                    raise
                wait = self.retry.retry_delay(retry)
                logger.warning(
                    "%s failed (%s); trying again in %s.", what, e, _duration(wait)
                )
                retry += 1
                self._sleep(wait)

    def _pace(self) -> None:
        """Wait until the next page request is due."""
        now = self._clock()
        wait = self._next_page_at - now
        if wait > 0:
            self._sleep(wait)
            now += wait
        interval = self.delay
        if self.jitter:
            interval *= random.uniform(1 - self.jitter, 1 + self.jitter)  # noqa: S311
        self._next_page_at = now + interval


def _duration(seconds: float) -> str:
    """``90`` as ``"1.5 min"``, ``5`` as ``"5 s"``."""
    if seconds >= 60:  # noqa: PLR2004
        return f"{seconds / 60:g} min"
    return f"{seconds:g} s"


def _write_metadata(video: Video, files: list[SavedFile], path: Path) -> Path:
    """Save the video's data and its saved files as JSON at ``path``."""
    data = video.to_dict(include_raw=True)
    data["files"] = [
        {
            "name": saved.path.name,
            "kind": saved.kind,
            "size_bytes": saved.size_bytes,
            "source": saved.source.name,
            "codec": saved.source.codec,
            "width": saved.source.width,
            "height": saved.source.height,
            "watermarked": saved.source.watermarked,
        }
        for saved in files
    ]
    partial = path.with_name(path.name + ".part")
    partial.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    partial.replace(path)
    return path
