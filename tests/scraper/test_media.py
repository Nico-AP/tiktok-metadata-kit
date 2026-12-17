"""Finding and choosing media files."""

import pytest

from tiktok_metadata_kit.scraper import MediaError, MediaSource
from tiktok_metadata_kit.scraper.media import (
    choose_video_source,
    file_extension,
    slideshow_sources,
    video_sources,
)

from .conftest import DOWNLOAD_URL, PLAY_URL, make_item, make_slideshow


def test_video_sources() -> None:
    sources = video_sources(make_item())

    assert [source.name for source in sources] == [
        "play",
        "bitrate:adapt_lowest_1080_1",
        "bitrate:normal_540_0",
        "download",
    ]
    play, hd, sd, download = sources
    assert (play.url, play.codec, play.size_bytes, play.watermarked) == (
        PLAY_URL,
        "h264",
        2500,
        False,
    )
    assert (hd.codec, hd.width, hd.height, hd.size_bytes) == ("h265", 1080, 1920, 1800)
    assert sd.codec == "h264"
    assert (download.url, download.watermarked) == (DOWNLOAD_URL, True)


def test_variant_without_codec_or_name() -> None:
    item = make_item()
    item["video"]["bitrateInfo"] = [
        {"PlayAddr": {"UrlList": ["https://v16.tiktokcdn.example/x.mp4"]}},
    ]
    variant = video_sources(item)[1]
    assert (variant.name, variant.codec) == ("bitrate", None)


def test_video_sources_without_video() -> None:
    assert video_sources({}) == []


def test_default_choice_is_the_clean_h264_player_stream() -> None:
    assert choose_video_source(video_sources(make_item())).name == "play"


def test_h265_player_stream_gives_way_to_h264_variant() -> None:
    item = make_item()
    item["video"]["codecType"] = "bytevc1"
    assert choose_video_source(video_sources(item)).name == "bitrate:normal_540_0"


def test_player_stream_in_other_codec_when_no_h264_exists() -> None:
    item = make_item()
    item["video"]["codecType"] = "h265"
    item["video"]["bitrateInfo"] = item["video"]["bitrateInfo"][:1]
    assert choose_video_source(video_sources(item)).name == "play"


def test_largest_variant_when_no_player_stream() -> None:
    item = make_item()
    del item["video"]["playAddr"]
    item["video"]["bitrateInfo"] = item["video"]["bitrateInfo"][:1]
    assert (
        choose_video_source(video_sources(item)).name == "bitrate:adapt_lowest_1080_1"
    )


def test_watermark_choice() -> None:
    chosen = choose_video_source(video_sources(make_item()), watermark=True)
    assert chosen.name == "download"


def test_no_suitable_stream() -> None:
    download_only = [
        MediaSource(kind="video", url="u", name="download", watermarked=True),
    ]
    with pytest.raises(MediaError, match="without watermark"):
        choose_video_source(download_only)
    with pytest.raises(MediaError, match="watermarked"):
        choose_video_source([], watermark=True)


def test_slideshow_sources() -> None:
    sources = slideshow_sources(make_slideshow())
    assert [source.kind for source in sources] == ["image", "image", "audio"]
    assert sources[0].url.endswith("1.jpeg")
    assert (sources[0].width, sources[0].height) == (1080, 1440)


@pytest.mark.parametrize(
    ("kind", "content_type", "extension"),
    [
        ("video", "video/mp4", ".mp4"),
        ("image", "image/webp", ".webp"),
        ("image", "image/jpeg; charset=binary", ".jpg"),
        ("audio", "audio/mp4", ".m4a"),
        ("audio", "", ".mp3"),
        ("image", "application/octet-stream", ".jpg"),
    ],
)
def test_file_extension(kind: str, content_type: str, extension: str) -> None:
    assert file_extension(kind, content_type) == extension
