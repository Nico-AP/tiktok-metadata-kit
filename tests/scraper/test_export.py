"""Saving videos to CSV and JSON Lines files."""

import csv
import gzip
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tiktok_metadata_kit.scraper import (
    MetadataWriter,
    PageStructureError,
    Video,
    VideoResult,
    VideoUnavailableError,
    save_metadata,
)
from tiktok_metadata_kit.scraper.export import CSV_COLUMNS, file_format

from .conftest import VIDEO_ID, make_item

MOMENT = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)


def results() -> list[VideoResult]:
    video = Video.from_raw(make_item(), scraped_at=MOMENT)
    return [
        VideoResult(input=VIDEO_ID, video_id=VIDEO_ID, status="ok", video=video),
        VideoResult(
            input="2",
            video_id="2",
            status="unavailable",
            error=VideoUnavailableError(10216, "private"),
        ),
        VideoResult(
            input="3",
            video_id="3",
            status="failed",
            error=PageStructureError("no data"),
        ),
    ]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("videos.csv", "csv"),
        ("videos.JSONL", "jsonl"),
        ("out/videos.jsonl.gz", "jsonl.gz"),
    ],
)
def test_file_format(name: str, expected: str) -> None:
    assert file_format(name) == expected


@pytest.mark.parametrize("name", ["videos.json", "videos.txt", "videos"])
def test_unknown_file_type(name: str) -> None:
    with pytest.raises(ValueError, match="Unknown file type"):
        file_format(name)


def test_save_csv(tmp_path: Path) -> None:
    path = save_metadata(results(), tmp_path / "out" / "videos.csv")

    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert list(rows[0]) == list(CSV_COLUMNS)
    assert [row["status"] for row in rows] == ["ok", "unavailable", "failed"]
    assert rows[0]["views"] == "1234"
    assert rows[0]["author_username"] == "someone"
    assert rows[0]["music_title"] == "original sound"
    assert rows[0]["hashtags"] == "world"
    assert rows[0]["is_ai_generated"] == "True"
    assert rows[0]["diversification_id"] == "10045"
    assert rows[0]["diversification_labels"] == "Movies & TV works, Entertainment"
    assert rows[0]["scraped_at"] == "2026-12-17T09:30:00+00:00"
    assert rows[0]["error"] == ""
    assert rows[1]["unavailable_reason"] == "private (10216)"
    assert rows[1]["views"] == ""
    assert rows[2]["error"] == "no data"


def test_save_json_lines(tmp_path: Path) -> None:
    path = save_metadata(results(), tmp_path / "videos.jsonl")

    records = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    assert [record["status"] for record in records] == ["ok", "unavailable", "failed"]
    assert records[0]["video"]["stats"]["views"] == 1234
    assert records[0]["video"]["raw"]["id"] == VIDEO_ID
    assert records[0]["error"] is None
    assert records[1]["video"] is None
    assert records[1]["unavailable_reason"] == "private (10216)"


def test_save_compressed_json_lines_without_raw(tmp_path: Path) -> None:
    path = save_metadata(results()[:1], tmp_path / "videos.jsonl.gz", include_raw=False)

    with gzip.open(path, "rt", encoding="utf-8") as handle:
        record = json.loads(handle.readline())
    assert record["video"]["id"] == VIDEO_ID
    assert "raw" not in record["video"]


def test_videos_can_be_saved_directly(tmp_path: Path) -> None:
    video = Video.from_raw(make_item())
    path = save_metadata([video], tmp_path / "videos.jsonl")
    record = json.loads(path.read_text("utf-8"))
    assert (record["input"], record["status"]) == (VIDEO_ID, "ok")


def test_each_video_is_on_disk_right_away(tmp_path: Path) -> None:
    path = tmp_path / "videos.jsonl"
    with MetadataWriter(path) as writer:
        writer.write(results()[0])
        assert len(path.read_text("utf-8").splitlines()) == 1


def test_extra_columns(tmp_path: Path) -> None:
    path = tmp_path / "videos.csv"
    with MetadataWriter(path, extra_columns=("note",)) as writer:
        writer.write(results()[0], note="checked")
        with pytest.raises(ValueError, match="Not in extra_columns: other"):
            writer.write(results()[0], other="x")
    with path.open(encoding="utf-8") as handle:
        row = next(csv.DictReader(handle))
    assert row["note"] == "checked"


def test_an_existing_file_is_replaced(tmp_path: Path) -> None:
    path = tmp_path / "videos.jsonl"
    path.write_text("old\n", encoding="utf-8")
    save_metadata(results()[:1], path)
    assert len(path.read_text("utf-8").splitlines()) == 1
