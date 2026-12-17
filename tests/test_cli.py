"""The ``tiktok-kit`` command-line tool, against a fake TikTok."""

import csv
import gzip
import json
from pathlib import Path

import httpx
import pytest

from tiktok_metadata_kit import cli
from tiktok_metadata_kit.scraper import TikTokScraper

from .scraper.conftest import (
    CAPTION_URL,
    PLAY_URL,
    VIDEO_ID,
    FakeTikTok,
    make_item,
    unavailable_page,
    video_page,
    with_caption,
)


@pytest.fixture
def tiktok(monkeypatch: pytest.MonkeyPatch) -> FakeTikTok:
    """Make the CLI's scraper talk to a fake TikTok, without pauses."""
    fake = FakeTikTok()

    def make_scraper(**_kwargs: object) -> TikTokScraper:
        scraper = TikTokScraper(delay=0, transport=httpx.MockTransport(fake))
        scraper._sleep = lambda _seconds: None
        return scraper

    monkeypatch.setattr(cli, "TikTokScraper", make_scraper)
    return fake


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_read_inputs(tmp_path: Path) -> None:
    file = tmp_path / "links.csv"
    file.write_text(
        "﻿name,link\n"
        f"first,https://www.tiktok.com/@a/video/{VIDEO_ID}\n"
        "# a comment\n"
        "\n"
        "second;123\n"
        "not a link\n",
        encoding="utf-8",
    )
    assert cli.read_inputs(["999", " "], file) == [
        "999",
        f"https://www.tiktok.com/@a/video/{VIDEO_ID}",
        "123",
        "not a link",
    ]


def test_read_inputs_plain_list(tmp_path: Path) -> None:
    file = tmp_path / "ids.txt"
    file.write_text("111\n222\n", encoding="utf-8")
    assert cli.read_inputs([], file) == ["111", "222"]


def test_videos_to_csv(tiktok: FakeTikTok, tmp_path: Path) -> None:
    tiktok.page(VIDEO_ID, video_page(with_caption(make_item())))
    tiktok.page("2", unavailable_page(10216, "private"))
    tiktok.answer(CAPTION_URL, (200, "WEBVTT\n", {}))
    output = tmp_path / "videos.csv"

    code = cli.main(["videos", VIDEO_ID, "2", "-o", str(output), "--captions"])

    assert code == 0
    rows = read_csv(output)
    assert [row["status"] for row in rows] == ["ok", "unavailable"]
    assert rows[0]["views"] == "1234"
    assert rows[0]["hashtags"] == "world"
    assert rows[0]["author_username"] == "someone"
    assert rows[0]["caption_file"].endswith(f"{VIDEO_ID}.vtt")
    assert Path(rows[0]["caption_file"]).read_text(encoding="utf-8") == "WEBVTT\n"
    assert rows[1]["unavailable_reason"] == "private (10216)"
    assert rows[1]["views"] == ""


def test_videos_to_json_lines(tiktok: FakeTikTok, tmp_path: Path) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    output = tmp_path / "videos.jsonl"

    assert cli.main(["videos", VIDEO_ID, "-o", str(output)]) == 0

    lines = output.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    assert record["status"] == "ok"
    assert record["caption_file"] == ""
    assert record["video"]["raw"]["id"] == VIDEO_ID


def test_videos_to_compressed_json_lines_with_captions(
    tiktok: FakeTikTok, tmp_path: Path
) -> None:
    tiktok.page(VIDEO_ID, video_page(with_caption(make_item())))
    tiktok.answer(CAPTION_URL, (200, "WEBVTT\n", {}))
    output = tmp_path / "videos.jsonl.gz"

    assert cli.main(["videos", VIDEO_ID, "-o", str(output), "--captions"]) == 0

    with gzip.open(output, "rt", encoding="utf-8") as handle:
        record = json.loads(handle.readline())
    assert record["video"]["id"] == VIDEO_ID
    assert (tmp_path / "videos_captions" / f"{VIDEO_ID}.vtt").is_file()


def test_videos_rejects_unknown_file_type(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(["videos", VIDEO_ID, "-o", "videos.json"])
    assert caught.value.code == 2
    assert ".jsonl" in capsys.readouterr().err


def test_download(tiktok: FakeTikTok, tmp_path: Path) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.page("2", unavailable_page(10204, "item doesn't exist"))
    tiktok.file(PLAY_URL, b"video", "video/mp4")
    folder = tmp_path / "downloads"

    code = cli.main(["download", VIDEO_ID, "2", "--folder", str(folder)])

    assert code == 0
    assert (folder / f"{VIDEO_ID}.mp4").read_bytes() == b"video"
    rows = read_csv(folder / "report.csv")
    assert [row["status"] for row in rows] == ["ok", "unavailable"]
    assert rows[0]["source"] == "play"
    assert rows[0]["size_bytes"] == "5"
    assert rows[1]["unavailable_reason"] == "not_found (10204)"
    assert not (folder / f"{VIDEO_ID}.json").exists()


def test_download_with_metadata(tiktok: FakeTikTok, tmp_path: Path) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.file(PLAY_URL, b"video", "video/mp4")

    code = cli.main(["download", VIDEO_ID, "--folder", str(tmp_path), "--metadata"])

    assert code == 0
    data = json.loads((tmp_path / f"{VIDEO_ID}.json").read_text(encoding="utf-8"))
    assert data["id"] == VIDEO_ID
    assert f"{VIDEO_ID}.json" in read_csv(tmp_path / "report.csv")[0]["files"]


def test_download_failure_is_reported(tiktok: FakeTikTok, tmp_path: Path) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.answer(PLAY_URL, (500, "", {}))

    assert cli.main(["download", VIDEO_ID, "--folder", str(tmp_path)]) == 0

    row = read_csv(tmp_path / "report.csv")[0]
    assert row["status"] == "failed"
    assert row["error"].startswith("Download failed")


def test_stops_when_tiktok_keeps_refusing(
    tiktok: FakeTikTok,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.page("2", "", status=403)
    output = tmp_path / "videos.csv"

    code = cli.main(["videos", VIDEO_ID, "2", "3", "-o", str(output)])

    assert code == 1
    assert [row["status"] for row in read_csv(output)] == ["ok"]
    err = capsys.readouterr().err
    assert "Stopped: TikTok keeps refusing" in err
    assert "remaining 2 video(s)" in err


def test_download_stops_after_failures_in_a_row(
    tiktok: FakeTikTok,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    inputs = [str(number) for number in range(1, 8)]
    for video_id in inputs:
        tiktok.page(video_id, "<html></html>")

    code = cli.main(["download", *inputs, "--folder", str(tmp_path)])

    assert code == 1
    assert len(read_csv(tmp_path / "report.csv")) == 5
    err = capsys.readouterr().err
    assert "Stopped after 5 videos in a row failed" in err
    assert "remaining 2 video(s)" in err


@pytest.mark.parametrize(
    "arguments",
    [
        ["videos"],
        ["download", "--file", "does-not-exist.txt"],
    ],
)
def test_usage_errors(arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(arguments)
    assert caught.value.code == 2


def test_interrupt(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def interrupted(_args: object) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run_videos", interrupted)
    assert cli.main(["videos", VIDEO_ID]) == 130
    assert "Interrupted" in capsys.readouterr().err
