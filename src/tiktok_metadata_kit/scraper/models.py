"""What the scraper returns: videos, captions and downloaded media."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .exceptions import ScraperError
from .parsers import find_original_caption, webvtt_to_text


def _int(value: Any) -> int | None:  # noqa: ANN401
    """TikTok sends numbers as numbers or as text; accept both."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str:  # noqa: ANN401
    return value if isinstance(value, str) else ""


@dataclass(frozen=True)
class Author:
    """The account that posted a video.

    Attributes:
        id: TikTok's ID of the account.
        username: The name in the profile link, without "@".
        nickname: The display name.
        verified: True if TikTok marks the account as verified.
    """

    id: str
    username: str
    nickname: str
    verified: bool

    @classmethod
    def from_raw(cls, data: dict[str, Any]) -> "Author":
        """Build from the ``author`` part of TikTok's video data."""
        return cls(
            id=str(data.get("id") or ""),
            username=_text(data.get("uniqueId")),
            nickname=_text(data.get("nickname")),
            verified=bool(data.get("verified")),
        )


@dataclass(frozen=True)
class Music:
    """The sound used in a video.

    Attributes:
        id: TikTok's ID of the sound.
        title: The sound's title.
        author: Who made the sound, as shown by TikTok.
        is_original: True if the sound was recorded for this video rather
            than taken from TikTok's sound library.
    """

    id: str
    title: str
    author: str
    is_original: bool

    @classmethod
    def from_raw(cls, data: dict[str, Any]) -> "Music":
        """Build from the ``music`` part of TikTok's video data."""
        return cls(
            id=str(data.get("id") or ""),
            title=_text(data.get("title")),
            author=_text(data.get("authorName")),
            is_original=bool(data.get("original")),
        )


@dataclass(frozen=True)
class VideoStats:
    """Engagement figures at the time the video was scraped.

    A figure TikTok did not provide is ``None``.

    Attributes:
        views: How often the video was played.
        likes: Number of likes.
        comments: Number of comments.
        shares: How often the video was shared.
        saves: How often the video was added to favourites.
        reposts: How often the video was reposted.
    """

    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None
    saves: int | None
    reposts: int | None

    @classmethod
    def from_raw(cls, item: dict[str, Any]) -> "VideoStats":
        """Build from TikTok's video data, which holds the figures twice."""
        # ``statsV2`` holds the figures as text, without the rounding that
        # ``stats`` sometimes applies; fall back to ``stats``.
        v2 = item.get("statsV2") or {}
        v1 = item.get("stats") or {}

        def figure(key: str) -> int | None:
            value = _int(v2.get(key))
            return value if value is not None else _int(v1.get(key))

        return cls(
            views=figure("playCount"),
            likes=figure("diggCount"),
            comments=figure("commentCount"),
            shares=figure("shareCount"),
            saves=figure("collectCount"),
            reposts=figure("repostCount"),
        )


@dataclass(frozen=True)
class Video:
    """A TikTok video (or slideshow) as found on its page.

    The most useful fields are available as plain attributes. Everything
    TikTok sent is kept in ``raw``, unchanged, for fields not listed here.

    Attributes:
        id: The video ID.
        url: Link to the video's page.
        description: The text posted with the video.
        created_at: When the video was posted (UTC).
        duration: Length in seconds.
        author: The account that posted the video.
        music: The sound used in the video.
        hashtags: The hashtags in the description, without "#".
        stats: Views, likes and other engagement figures.
        is_slideshow: True for photo posts: images with music instead of a
            video.
        is_ad: True if TikTok marks the video as an ad.
        language: Language of the description as detected by TikTok, e.g.
            ``"de"``.
        location: Country code of where the video was posted, e.g. ``"DE"``.
        has_caption: True if TikTok has a caption (transcript) in the spoken
            language; get it with :meth:`TikTokScraper.get_caption`.
        raw: The complete video data from the page (TikTok's ``itemStruct``).
    """

    id: str
    url: str
    description: str
    created_at: datetime | None
    duration: int | None
    author: Author
    music: Music
    hashtags: list[str]
    stats: VideoStats
    is_slideshow: bool
    is_ad: bool
    language: str
    location: str
    has_caption: bool
    raw: dict[str, Any] = field(repr=False)

    @classmethod
    def from_raw(cls, item: dict[str, Any]) -> "Video":
        """Build a :class:`Video` from TikTok's video data (``itemStruct``)."""
        video_id = str(item.get("id") or "")
        if not video_id:
            msg = "The video data has no ID."
            raise ScraperError(msg)
        author = Author.from_raw(item.get("author") or {})
        is_slideshow = bool(item.get("imagePost"))
        kind = "photo" if is_slideshow else "video"
        created = _int(item.get("createTime"))
        hashtags = [
            title
            for challenge in item.get("challenges") or []
            if isinstance(challenge, dict) and (title := _text(challenge.get("title")))
        ]
        username = author.username or "tiktok"
        return cls(
            id=video_id,
            url=f"https://www.tiktok.com/@{username}/{kind}/{video_id}",
            description=_text(item.get("desc")),
            created_at=datetime.fromtimestamp(created, tz=UTC) if created else None,
            duration=_int((item.get("video") or {}).get("duration")),
            author=author,
            music=Music.from_raw(item.get("music") or {}),
            hashtags=hashtags,
            stats=VideoStats.from_raw(item),
            is_slideshow=is_slideshow,
            is_ad=bool(item.get("isAd")),
            language=_text(item.get("textLanguage")),
            location=_text(item.get("locationCreated")),
            has_caption=find_original_caption(item) is not None,
            raw=item,
        )


@dataclass(frozen=True)
class Caption:
    """A video's caption (transcript) in the language spoken in the video.

    Attributes:
        language: TikTok's language tag, e.g. ``"deu-DE"``.
        is_auto_generated: True if TikTok generated it automatically,
            ``None`` if unknown.
        vtt: The caption file as downloaded (WebVTT format, with timestamps).
    """

    language: str
    is_auto_generated: bool | None
    vtt: str

    @property
    def text(self) -> str:
        """The spoken text only, without timestamps, as one line."""
        return webvtt_to_text(self.vtt)


MediaKind = Literal["video", "image", "audio"]


@dataclass(frozen=True)
class MediaSource:
    """One file TikTok offers for a video: a video stream, an image or audio.

    Media links expire after a while and only work in the session that loaded
    the video page: download soon after getting the video, with the same
    scraper.

    Attributes:
        kind: ``"video"``, ``"image"`` or ``"audio"``.
        url: Where TikTok serves the file.
        name: Which of TikTok's offers this is: ``"play"`` (the web player's
            stream), ``"download"`` (TikTok's download file),
            ``"bitrate:<name>"`` (one of several qualities), ``"image"`` or
            ``"audio"``.
        codec: Video codec, e.g. ``"h264"`` or ``"h265"``, if known.
        width: Width in pixels, if known.
        height: Height in pixels, if known.
        size_bytes: File size as announced by TikTok, if known.
        watermarked: Whether the video carries TikTok's watermark. Based on
            what is known about TikTok's offers, not checked in the file;
            ``None`` if unknown.
    """

    kind: MediaKind
    url: str = field(repr=False)
    name: str
    codec: str | None = None
    width: int | None = None
    height: int | None = None
    size_bytes: int | None = None
    watermarked: bool | None = None


@dataclass(frozen=True)
class SavedFile:
    """A file written by :meth:`TikTokScraper.download_media`.

    Attributes:
        path: Where the file was saved.
        kind: ``"video"``, ``"image"`` or ``"audio"``.
        size_bytes: The file's size.
        source: The offer the file was downloaded from.
    """

    path: Path
    kind: MediaKind
    size_bytes: int
    source: MediaSource


@dataclass(frozen=True)
class SavedMedia:
    """Everything :meth:`TikTokScraper.download_media` saved for one video.

    Attributes:
        video_id: The video ID.
        is_slideshow: True if the files are a slideshow's images and audio.
        files: The saved files, in order.
    """

    video_id: str
    is_slideshow: bool
    files: list[SavedFile]

    @property
    def paths(self) -> list[Path]:
        """The paths of all saved files."""
        return [saved.path for saved in self.files]

    @property
    def size_bytes(self) -> int:
        """Total size of all saved files."""
        return sum(saved.size_bytes for saved in self.files)


ResultStatus = Literal["ok", "unavailable", "failed"]


@dataclass(frozen=True)
class VideoResult:
    """The outcome for one video passed to :meth:`TikTokScraper.get_videos`.

    Attributes:
        input: The ID or link as it was passed in.
        video_id: The video ID, or ``None`` if none could be read from
            ``input``.
        status: ``"ok"``, ``"unavailable"`` (deleted, private, ...) or
            ``"failed"`` (anything else, e.g. an invalid link).
        video: The video, if ``status`` is ``"ok"``.
        error: What went wrong, if ``status`` is not ``"ok"``.
    """

    input: int | str
    video_id: str | None
    status: ResultStatus
    video: Video | None = None
    error: ScraperError | None = None

    @property
    def ok(self) -> bool:
        """True if the video was scraped."""
        return self.status == "ok"
