"""Turning TikTok's data into videos, captions and errors."""

import json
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
    assert video.is_ai_generated is True
    assert video.diversification_id == 10045
    assert video.diversification_labels == ["Movies & TV works", "Entertainment"]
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


def test_video_records_when_it_was_scraped() -> None:
    moment = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
    assert Video.from_raw(make_item(), scraped_at=moment).scraped_at == moment
    before = datetime.now(tz=UTC)
    assert Video.from_raw(make_item()).scraped_at >= before


def test_video_without_diversification() -> None:
    item = make_item(IsAigc=None)
    del item["diversificationId"], item["diversificationLabels"]
    video = Video.from_raw(item)

    assert video.is_ai_generated is False
    assert video.diversification_id is None
    assert video.diversification_labels == []


def test_video_to_dict() -> None:
    moment = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
    data = Video.from_raw(make_item(), scraped_at=moment).to_dict()

    assert data["id"] == VIDEO_ID
    assert data["created_at"] == "2025-02-12T11:29:16+00:00"
    assert data["scraped_at"] == "2026-12-17T09:30:00+00:00"
    assert data["author"]["username"] == "someone"
    assert data["music"]["is_original"] is True
    assert data["stats"]["views"] == 1234
    assert data["hashtags"] == ["world"]
    assert data["is_ai_generated"] is True
    assert data["diversification_id"] == 10045
    assert data["diversification_labels"] == ["Movies & TV works", "Entertainment"]
    assert "raw" not in data
    assert json.loads(json.dumps(data)) == data


def test_video_to_dict_with_raw() -> None:
    item = make_item()
    assert Video.from_raw(item).to_dict(include_raw=True)["raw"] == item
