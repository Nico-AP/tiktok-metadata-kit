"""Get public TikTok video data from tiktok.com, without an account.

Start with :class:`TikTokScraper`::

    from tiktok_metadata_kit.scraper import TikTokScraper

    with TikTokScraper() as scraper:
        video = scraper.get_video("https://www.tiktok.com/@user/video/7470493179767344430")
        print(video.description, video.stats.views)

What you get back:

* :class:`Video` with :class:`Author`, :class:`Music` and :class:`VideoStats`
* :class:`Caption`, the transcript in the language spoken in the video
* :class:`SavedMedia` (made of :class:`SavedFile`) for downloaded files, and
  :class:`MediaSource` for the files TikTok offers
* :class:`VideoResult`, one per video, from :meth:`TikTokScraper.get_videos`

The function :func:`save_metadata` and :class:`MetadataWriter` save the
information about videos (not their media) to a CSV or JSON Lines file.

:class:`RetryPolicy` sets when the scraper tries again, pauses or gives up.
Errors all derive from :class:`ScraperError`.
"""

from .exceptions import (
    BlockedError,
    InvalidVideoError,
    MediaError,
    PageStructureError,
    RequestError,
    ScraperError,
    StoppedError,
    TooManyBlocksError,
    TooManyFailuresError,
    VideoUnavailableError,
)
from .export import MetadataWriter, save_metadata
from .models import (
    Author,
    Caption,
    MediaSource,
    Music,
    SavedFile,
    SavedMedia,
    Video,
    VideoResult,
    VideoStats,
)
from .parsers import parse_video_id
from .retry import RetryPolicy
from .scraper import TikTokScraper

__all__ = [
    "Author",
    "BlockedError",
    "Caption",
    "InvalidVideoError",
    "MediaError",
    "MediaSource",
    "MetadataWriter",
    "Music",
    "PageStructureError",
    "RequestError",
    "RetryPolicy",
    "SavedFile",
    "SavedMedia",
    "ScraperError",
    "StoppedError",
    "TikTokScraper",
    "TooManyBlocksError",
    "TooManyFailuresError",
    "Video",
    "VideoResult",
    "VideoStats",
    "VideoUnavailableError",
    "parse_video_id",
    "save_metadata",
]
