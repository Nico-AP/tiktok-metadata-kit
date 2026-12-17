"""Reading links, pages and captions."""

import pytest

from tiktok_metadata_kit.scraper import (
    InvalidVideoError,
    PageStructureError,
    VideoUnavailableError,
    parse_video_id,
)
from tiktok_metadata_kit.scraper.parsers import (
    extract_item_struct,
    find_original_caption,
    webvtt_to_text,
)

from .conftest import VIDEO_ID, make_item, page_html, video_page, with_caption


@pytest.mark.parametrize(
    "value",
    [
        int(VIDEO_ID),
        VIDEO_ID,
        f"  {VIDEO_ID}  ",
        f"https://www.tiktok.com/@someone/video/{VIDEO_ID}",
        f"https://www.tiktok.com/@someone/video/{VIDEO_ID}?is_from_webapp=1&lang=de",
        f"https://www.tiktok.com/@someone/photo/{VIDEO_ID}",
        f"www.tiktok.com/@someone/video/{VIDEO_ID}/",
        f"https://m.tiktok.com/v/{VIDEO_ID}.html",
        f"https://www.tiktok.com/embed/v2/{VIDEO_ID}",
        f"HTTPS://WWW.TIKTOK.COM/@someone/video/{VIDEO_ID}",
    ],
)
def test_parse_video_id_accepts_ids_and_links(value: int | str) -> None:
    assert parse_video_id(value) == VIDEO_ID


@pytest.mark.parametrize(
    "value",
    [
        "",
        "hello",
        0,
        -5,
        True,
        "https://www.tiktok.com/@someone",
        f"https://example.com/video/{VIDEO_ID}",
        f"https://nottiktok.com/@a/video/{VIDEO_ID}",
    ],
)
def test_parse_video_id_rejects_other_values(value: int | str) -> None:
    with pytest.raises(InvalidVideoError):
        parse_video_id(value)


def test_parse_video_id_explains_short_links() -> None:
    with pytest.raises(InvalidVideoError, match="Short links"):
        parse_video_id("https://vm.tiktok.com/ZMabc123/")


def test_invalid_video_error_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="Not a TikTok video"):
        parse_video_id("hello")


def test_extract_item_struct_returns_the_video_data() -> None:
    item = make_item()
    assert extract_item_struct(video_page(item)) == item


def test_extract_item_struct_reports_unavailable_videos() -> None:
    page = page_html(
        {
            "webapp.video-detail": {
                "statusCode": 10204,
                "statusMsg": "item doesn't exist",
            }
        },
    )
    with pytest.raises(VideoUnavailableError) as caught:
        extract_item_struct(page)
    assert caught.value.status_code == 10204
    assert caught.value.status_msg == "item doesn't exist"
    assert caught.value.reason == "not_found"


@pytest.mark.parametrize(
    ("page", "message"),
    [
        ("<html>no data</html>", "no video data"),
        (
            '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__">{broken</script>',
            "not valid JSON",
        ),
        (page_html({"webapp.video-detail": {"statusCode": 0}}), "has no 'itemInfo'"),
        (page_html({}), "has no 'webapp.video-detail'"),
        (
            page_html({"webapp.video-detail": {"itemInfo": {"itemStruct": {}}}}),
            "is empty",
        ),
    ],
)
def test_extract_item_struct_reports_unexpected_pages(page: str, message: str) -> None:
    with pytest.raises(PageStructureError, match=message):
        extract_item_struct(page)


def test_find_original_caption_skips_translations() -> None:
    caption = find_original_caption(with_caption(make_item()))
    assert caption is not None
    assert caption["language"] == "deu-DE"


def test_find_original_caption_without_captions() -> None:
    assert find_original_caption(make_item()) is None
    assert find_original_caption({"video": {}}) is None


def test_webvtt_to_text() -> None:
    vtt = (
        "WEBVTT\r\n\r\n"
        "NOTE a comment\n\n"
        "1\n00:00:00.000 --> 00:00:01.000\nHello <c.yellow>there</c>\n\n"
        "00:00:01.000 --> 00:00:02.000\nsecond   line\nand more\n\n"
        "not a cue\n"
    )
    assert webvtt_to_text(vtt) == "Hello there second line and more"
