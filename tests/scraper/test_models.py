"""Turning TikTok's data into videos, captions and errors."""

from datetime import UTC, datetime

import pytest

from tiktok_metadata_kit.scraper import (
    Caption,
    ScraperError,
    Video,
    VideoStats,
    VideoUnavailableError,
)

from .conftest import VIDEO_ID, make_item, make_slideshow, with_caption


def test_video_from_raw() -> None:
    item = make_item()
    video = Video.from_raw(item)

    assert video.id == VIDEO_ID
    assert video.url == f"https://www.tiktok.com/@someone/video/{VIDEO_ID}"
    assert video.description == "Hello #world"
    assert video.created_at == datetime(2025, 2, 12, 11, 29, 16, tzinfo=UTC)
    assert video.duration == 19
    assert video.author.username == "someone"
    assert video.author.nickname == "Some One"
    assert video.author.verified is True
    assert video.music.title == "original sound"
    assert video.music.is_original is True
    assert video.hashtags == ["world"]
    assert video.stats == VideoStats(
        views=1234,
        likes=56,
        comments=7,
        shares=8,
        saves=9,
        reposts=0,
    )
    assert video.is_slideshow is False
    assert video.is_ad is False
    assert video.language == "en"
    assert video.location == "DE"
    assert video.has_caption is False
    assert video.raw is item


def test_video_stats_fall_back_to_rounded_stats() -> None:
    video = Video.from_raw(make_item(statsV2=None))
    assert video.stats.views == 1000
    assert video.stats.likes == 10
    assert video.stats.comments is None


def test_video_tolerates_missing_fields() -> None:
    video = Video.from_raw({"id": VIDEO_ID})
    assert video.url == f"https://www.tiktok.com/@tiktok/video/{VIDEO_ID}"
    assert video.description == ""
    assert video.created_at is None
    assert video.duration is None
    assert video.author.username == ""
    assert video.hashtags == []
    assert video.stats.views is None


def test_video_without_id_is_rejected() -> None:
    with pytest.raises(ScraperError, match="no ID"):
        Video.from_raw({"desc": "x"})


def test_slideshow() -> None:
    video = Video.from_raw(make_slideshow())
    assert video.is_slideshow is True
    assert video.url == f"https://www.tiktok.com/@someone/photo/{VIDEO_ID}"


def test_has_caption() -> None:
    assert Video.from_raw(with_caption(make_item())).has_caption is True


def test_caption_text() -> None:
    caption = Caption(
        language="deu-DE",
        is_auto_generated=True,
        vtt="WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nHallo Welt\n",
    )
    assert caption.text == "Hallo Welt"


@pytest.mark.parametrize(
    ("code", "reason"),
    [(10204, "not_found"), (10216, "private"), (10217, "unavailable"), (1, "unknown")],
)
def test_unavailable_reasons(code: int, reason: str) -> None:
    error = VideoUnavailableError(code, "message")
    assert error.reason == reason
    assert str(code) in str(error)
    assert "message" in str(error)
