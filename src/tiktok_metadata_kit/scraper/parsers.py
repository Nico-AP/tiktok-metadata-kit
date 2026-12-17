"""Reading TikTok's pages and links. Internal: use :class:`TikTokScraper`."""

import json
import re
from typing import Any
from urllib.parse import urlsplit

from .exceptions import InvalidVideoError, PageStructureError, VideoUnavailableError

_REHYDRATION_SCRIPT_RE = re.compile(
    r'<script[^>]*\bid="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
    re.DOTALL,
)

# Where a video page keeps the video: the "item struct".
_VIDEO_DATA_PATH = (
    "__DEFAULT_SCOPE__",
    "webapp.video-detail",
    "itemInfo",
    "itemStruct",
)

# The video ID in a link: .../video/<id>, .../photo/<id>, .../v/<id>.html,
# .../embed/v2/<id>.
_LINK_ID_RE = re.compile(r"/(?:video|photo|v|embed(?:/v2)?)/(\d+)(?:\.html)?(?:/|$)")
_SHORT_LINK_HOSTS = frozenset({"vm.tiktok.com", "vt.tiktok.com"})

_WEBVTT_NON_CUE_BLOCKS = ("WEBVTT", "NOTE", "STYLE", "REGION")
# Inline markup inside cue text, e.g. <c.yellow>, <v Speaker>, <00:00:01.000>.
_WEBVTT_TAG_RE = re.compile(r"<[^>]*>")


def parse_video_id(video: int | str) -> str:
    """Get the video ID from an ID or a TikTok link.

    Args:
        video: A video ID (``7470493179767344430``, as number or text) or a
            link such as ``https://www.tiktok.com/@user/video/7470493179767344430``.
            Photo (slideshow) links work too.

    Returns:
        The video ID as text.

    Raises:
        InvalidVideoError: No video ID could be found, or the value is a
            short link (``vm.tiktok.com/...``), which cannot be read without
            opening it.
    """
    if isinstance(video, bool):
        msg = f"Not a TikTok video ID or link: {video!r}"
        raise InvalidVideoError(msg)
    if isinstance(video, int):
        if video <= 0:
            msg = f"Not a TikTok video ID: {video!r}"
            raise InvalidVideoError(msg)
        return str(video)

    text = str(video).strip()
    if text.isdigit():
        return text

    link = text if "://" in text else f"https://{text}"
    parts = urlsplit(link)
    host = (parts.hostname or "").lower()
    if host in _SHORT_LINK_HOSTS:
        msg = (
            f"Short links cannot be used: {text}. Open the link in a browser "
            f"and copy the full address (it contains /video/ or /photo/)."
        )
        raise InvalidVideoError(msg)
    if host == "tiktok.com" or host.endswith(".tiktok.com"):
        match = _LINK_ID_RE.search(parts.path)
        if match:
            return match.group(1)
    msg = f"Not a TikTok video ID or link: {text}"
    raise InvalidVideoError(msg)


def extract_item_struct(page_html: str) -> dict[str, Any]:
    """Get the video data embedded in a video page.

    Raises:
        VideoUnavailableError: TikTok put a status code where the video data
            should be (deleted, private, ...).
        PageStructureError: The page has no data, or not where expected.
    """
    match = _REHYDRATION_SCRIPT_RE.search(page_html)
    if not match:
        msg = "The page contains no video data."
        raise PageStructureError(msg)
    try:
        data: Any = json.loads(match.group(1))
    except json.JSONDecodeError as e:
        msg = f"The page's video data is not valid JSON: {e}"
        raise PageStructureError(msg) from e

    for key in _VIDEO_DATA_PATH:
        if isinstance(data, dict) and key in data:
            data = data[key]
            continue
        # Where the video is missing, TikTok leaves a status in its place.
        status_code = data.get("statusCode") if isinstance(data, dict) else None
        if isinstance(status_code, int) and status_code != 0:
            raise VideoUnavailableError(status_code, data.get("statusMsg") or "")
        msg = f"The page's video data has no '{key}'."
        raise PageStructureError(msg)

    if not isinstance(data, dict) or not data:
        msg = "The page's video data is empty."
        raise PageStructureError(msg)
    return data


def find_original_caption(item: dict[str, Any]) -> dict[str, Any] | None:
    """Find the caption in the language spoken in the video.

    TikTok lists captions under ``video.claInfo.captionInfos``; besides the
    original there may be machine translations. Only WebVTT is considered.
    """
    video = item.get("video") or {}
    captions = (video.get("claInfo") or {}).get("captionInfos") or []
    for caption in captions:
        if (
            isinstance(caption, dict)
            and caption.get("isOriginalCaption")
            and caption.get("captionFormat") == "webvtt"
            and caption.get("url")
        ):
            return caption
    return None


def webvtt_to_text(vtt: str) -> str:
    """Reduce a WebVTT caption file to its spoken text, as one line."""
    texts: list[str] = []
    normalized = vtt.replace("\r\n", "\n").replace("\r", "\n")
    for block in re.split(r"\n\s*\n", normalized):
        lines = [line.strip() for line in block.strip().split("\n")]
        if lines[0].startswith(_WEBVTT_NON_CUE_BLOCKS):
            continue
        # A cue is an optional identifier line, the timing line, then text.
        timing = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing is None:
            continue
        texts.extend(_WEBVTT_TAG_RE.sub("", line) for line in lines[timing + 1 :])
    return " ".join(" ".join(texts).split())
