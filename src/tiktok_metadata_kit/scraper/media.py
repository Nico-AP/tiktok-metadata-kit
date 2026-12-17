"""Finding a video's media files in its page data.

Internal helpers for :class:`TikTokScraper`; the scraper's
:meth:`~TikTokScraper.list_media` and :meth:`~TikTokScraper.download_media`
are the public way to use them.
"""

from typing import Any

from .exceptions import MediaError
from .models import MediaSource, _int


def _codec_name(value: Any) -> str | None:  # noqa: ANN401
    """TikTok's codec labels ("h264", "bytevc1", "h265_hvc1", ...) in plain terms."""
    if not isinstance(value, str) or not value:
        return None
    label = value.lower()
    if "bytevc2" in label or "266" in label:
        return "h266"
    if "bytevc1" in label or "265" in label or "hevc" in label:
        return "h265"
    if "264" in label:
        return "h264"
    return label


def _first_url(value: Any) -> str | None:  # noqa: ANN401
    """A URL given directly, or the first entry of a ``urlList``/``UrlList``."""
    if isinstance(value, str) and value:
        return value
    if isinstance(value, dict):
        urls = value.get("urlList") or value.get("UrlList") or []
        for url in urls:
            if isinstance(url, str) and url:
                return url
    return None


def video_sources(item_struct: dict[str, Any]) -> list[MediaSource]:
    """All video streams the page offers, the web player's stream first.

    The ``download`` stream is assumed to carry TikTok's watermark, the
    others not (yt-dlp makes the same assumption). Streams in ``h266``
    (ByteDance's own codec, which common players cannot play) are left out.

    Args:
        item_struct: TikTok's video data from the page, as in ``Video.raw``.
    """
    video = item_struct.get("video") or {}
    width, height = _int(video.get("width")), _int(video.get("height"))
    sources: list[MediaSource] = []

    play_url = _first_url(video.get("playAddr"))
    if play_url:
        sources.append(
            MediaSource(
                kind="video",
                url=play_url,
                name="play",
                codec=_codec_name(video.get("codecType")),
                width=width,
                height=height,
                size_bytes=_int(video.get("size")),
                watermarked=False,
            ),
        )

    for variant in video.get("bitrateInfo") or []:
        if not isinstance(variant, dict):
            continue

        address = variant.get("PlayAddr") or {}
        url = _first_url(address)
        if not url:
            continue

        codec = _codec_name(variant.get("CodecType"))
        if codec == "h266":
            continue
        gear = variant.get("GearName")
        sources.append(
            MediaSource(
                kind="video",
                url=url,
                name=f"bitrate:{gear}" if gear else "bitrate",
                codec=codec,
                width=_int(address.get("Width")),
                height=_int(address.get("Height")),
                size_bytes=_int(address.get("DataSize")),
                watermarked=False,
            ),
        )

    download_url = _first_url(video.get("downloadAddr"))
    if download_url:
        sources.append(
            MediaSource(
                kind="video",
                url=download_url,
                name="download",
                width=width,
                height=height,
                watermarked=True,
            ),
        )
    return sources


def choose_video_source(
    sources: list[MediaSource],
    *,
    watermark: bool = False,
) -> MediaSource:
    """Pick the stream to download.

    Without watermark (the default): the web player's stream if it is H.264,
    otherwise the largest H.264 quality variant, otherwise the web player's
    stream in whatever codec, otherwise the largest variant. With watermark:
    TikTok's download file.

    Raises:
        MediaError: No suitable stream is offered.
    """
    if watermark:
        for source in sources:
            if source.watermarked:
                return source
        msg = "TikTok offers no watermarked download for this video."
        raise MediaError(msg)

    clean = [source for source in sources if source.watermarked is False]
    play = next((source for source in clean if source.name == "play"), None)
    variants = sorted(
        (source for source in clean if source.name != "play"),
        key=lambda source: source.height or 0,
        reverse=True,
    )
    if play is not None and play.codec in (None, "h264"):
        return play
    h264 = [source for source in variants if source.codec == "h264"]
    if h264:
        return h264[0]
    if play is not None:
        return play
    if variants:
        return variants[0]
    msg = "TikTok offers no video stream without watermark for this video."
    raise MediaError(msg)


def slideshow_sources(item_struct: dict[str, Any]) -> list[MediaSource]:
    """The images of a slideshow in order, followed by its music if any.

    Args:
        item_struct: TikTok's video data from the page, as in ``Video.raw``.
    """
    sources: list[MediaSource] = []
    for image in (item_struct.get("imagePost") or {}).get("images") or []:
        if not isinstance(image, dict):
            continue
        url = _first_url(image.get("imageURL"))
        if url:
            sources.append(
                MediaSource(
                    kind="image",
                    url=url,
                    name="image",
                    width=_int(image.get("imageWidth")),
                    height=_int(image.get("imageHeight")),
                ),
            )
    audio_url = _first_url((item_struct.get("music") or {}).get("playUrl"))
    if audio_url:
        sources.append(MediaSource(kind="audio", url=audio_url, name="audio"))
    return sources


_EXTENSIONS = {
    "video/mp4": ".mp4",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/aac": ".aac",
}
_DEFAULT_EXTENSIONS = {"video": ".mp4", "image": ".jpg", "audio": ".mp3"}


def file_extension(kind: str, content_type: str) -> str:
    """The file extension for a download, from its content type."""
    mime = content_type.split(";", 1)[0].strip().lower()
    return _EXTENSIONS.get(mime, _DEFAULT_EXTENSIONS.get(kind, ""))
