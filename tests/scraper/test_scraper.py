"""The scraper against a fake TikTok."""

import json
import logging
from pathlib import Path

import httpx
import pytest

from tiktok_metadata_kit.scraper import (
    BlockedError,
    InvalidVideoError,
    MediaError,
    MediaSource,
    PageStructureError,
    RequestError,
    RetryPolicy,
    StoppedError,
    TikTokScraper,
    TooManyBlocksError,
    TooManyFailuresError,
    VideoUnavailableError,
)

from .conftest import (
    CAPTION_URL,
    DOWNLOAD_URL,
    PLAY_URL,
    VIDEO_ID,
    FakeTikTok,
    make_item,
    make_slideshow,
    unavailable_page,
    video_page,
    with_caption,
)

PAGE_URL = f"https://www.tiktok.com/@tiktok/video/{VIDEO_ID}"
MAIN_URL = "https://www.tiktok.com/"


def page_url(video_id: str) -> str:
    return f"https://www.tiktok.com/@tiktok/video/{video_id}"


def scraper_with(
    tiktok: FakeTikTok, sleeps: list[float], policy: RetryPolicy
) -> TikTokScraper:
    scraper = TikTokScraper(
        delay=0, retry=policy, transport=httpx.MockTransport(tiktok)
    )
    scraper._sleep = sleeps.append
    return scraper


def test_get_video(scraper: TikTokScraper, tiktok: FakeTikTok) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))

    video = scraper.get_video(f"https://www.tiktok.com/@someone/video/{VIDEO_ID}")

    assert video.id == VIDEO_ID
    assert video.stats.views == 1234
    # The main page is loaded once, for cookies, before the first video.
    assert tiktok.urls() == ["https://www.tiktok.com/", PAGE_URL]
    assert "Mozilla" in tiktok.requests[1].headers["user-agent"]


def test_cookies_are_fetched_only_once(
    scraper: TikTokScraper, tiktok: FakeTikTok
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    scraper.get_video(VIDEO_ID)
    scraper.get_video(VIDEO_ID)
    assert tiktok.urls().count("https://www.tiktok.com/") == 1


# --- Blocks: pauses and giving up ---


def test_block_pauses_and_retries_with_fresh_cookies(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
    caplog: pytest.LogCaptureFixture,
) -> None:
    tiktok.answer(PAGE_URL, (403, "", {}), (200, video_page(make_item()), {}))

    with caplog.at_level(logging.WARNING):
        assert scraper.get_video(VIDEO_ID).id == VIDEO_ID

    assert sleeps == [60.0]
    assert tiktok.urls() == [MAIN_URL, PAGE_URL, MAIN_URL, PAGE_URL]
    assert "pausing 1 min" in caplog.text


def test_pauses_double_then_the_scraper_gives_up(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
) -> None:
    tiktok.page(VIDEO_ID, "", status=429)

    with pytest.raises(TooManyBlocksError, match="keeps refusing") as caught:
        scraper.get_video(VIDEO_ID)

    assert sleeps == [60.0, 120.0, 240.0]
    assert isinstance(caught.value, StoppedError)
    assert isinstance(caught.value.__cause__, BlockedError)
    assert caught.value.__cause__.http_status == 429


def test_pause_follows_retry_after_up_to_the_longest_pause(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
) -> None:
    tiktok.answer(
        PAGE_URL,
        (429, "", {"retry-after": "300"}),
        (429, "", {"retry-after": "5000"}),
        (200, video_page(make_item()), {}),
    )
    scraper.get_video(VIDEO_ID)
    assert sleeps == [300.0, 600.0]


def test_retry_after_as_a_date_is_ignored(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
) -> None:
    tiktok.answer(
        PAGE_URL,
        (429, "", {"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}),
        (200, video_page(make_item()), {}),
    )
    scraper.get_video(VIDEO_ID)
    assert sleeps == [60.0]


def test_without_pauses_a_block_raises_right_away(
    tiktok: FakeTikTok, sleeps: list[float]
) -> None:
    tiktok.page(VIDEO_ID, "", status=403)
    scraper = scraper_with(tiktok, sleeps, RetryPolicy(max_cooldowns=0))
    with scraper, pytest.raises(BlockedError, match="HTTP 403"):
        scraper.get_video(VIDEO_ID)
    assert sleeps == []
    assert tiktok.urls() == [MAIN_URL, PAGE_URL]


def test_after_giving_up_the_next_block_raises_until_a_page_loads(
    tiktok: FakeTikTok, sleeps: list[float]
) -> None:
    policy = RetryPolicy(max_cooldowns=1)
    with scraper_with(tiktok, sleeps, policy) as scraper:
        tiktok.page(VIDEO_ID, "", status=403)
        with pytest.raises(TooManyBlocksError):
            scraper.get_video(VIDEO_ID)
        with pytest.raises(TooManyBlocksError):
            scraper.get_video(VIDEO_ID)
        assert sleeps == [60.0]

        tiktok.page(VIDEO_ID, video_page(make_item()))
        scraper.get_video(VIDEO_ID)
        tiktok.answer(PAGE_URL, (403, "", {}), (200, video_page(make_item()), {}))
        scraper.get_video(VIDEO_ID)
        assert sleeps == [60.0, 60.0]


# --- Failed requests: retries ---


def test_server_errors_are_retried(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
) -> None:
    tiktok.answer(
        PAGE_URL, (500, "", {}), (503, "", {}), (200, video_page(make_item()), {})
    )
    assert scraper.get_video(VIDEO_ID).id == VIDEO_ID
    assert sleeps == [2.0, 4.0]


def test_get_video_unavailable(scraper: TikTokScraper, tiktok: FakeTikTok) -> None:
    tiktok.page(VIDEO_ID, unavailable_page(10216, "private"))
    with pytest.raises(VideoUnavailableError) as caught:
        scraper.get_video(VIDEO_ID)
    assert caught.value.reason == "private"


def test_server_error_raises_after_the_retries(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
) -> None:
    tiktok.page(VIDEO_ID, "", status=500)
    with pytest.raises(RequestError, match="HTTP 500") as caught:
        scraper.get_video(VIDEO_ID)
    assert caught.value.http_status == 500
    assert tiktok.urls().count(PAGE_URL) == 3


def test_network_error_raises_after_the_retries(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
) -> None:
    tiktok.answer(PAGE_URL, httpx.ConnectError("no network"))
    with pytest.raises(RequestError, match="no network") as caught:
        scraper.get_video(VIDEO_ID)
    assert caught.value.http_status is None
    assert tiktok.urls().count(PAGE_URL) == 3


def test_other_http_errors_are_not_retried(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
) -> None:
    tiktok.page(VIDEO_ID, "", status=410)
    with pytest.raises(RequestError, match="HTTP 410"):
        scraper.get_video(VIDEO_ID)
    assert sleeps == []
    assert tiktok.urls().count(PAGE_URL) == 1


def test_get_video_invalid_input_makes_no_request(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
) -> None:
    with pytest.raises(InvalidVideoError):
        scraper.get_video("not a link")
    assert tiktok.requests == []


def test_get_videos_gives_one_result_per_video(
    scraper: TikTokScraper, tiktok: FakeTikTok
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.page("2", unavailable_page(10204, "item doesn't exist"))
    tiktok.page("3", "<html></html>")

    results = list(scraper.get_videos([VIDEO_ID, "2", "3", "nope"]))

    assert [result.status for result in results] == [
        "ok",
        "unavailable",
        "failed",
        "failed",
    ]
    assert results[0].ok
    assert results[0].video is not None
    assert results[0].error is None
    assert not results[1].ok
    assert isinstance(results[1].error, VideoUnavailableError)
    assert isinstance(results[2].error, PageStructureError)
    assert results[3].video_id is None
    assert results[3].input == "nope"


def test_get_videos_stops_when_tiktok_keeps_refusing(
    scraper: TikTokScraper, tiktok: FakeTikTok
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.page("2", "", status=403)
    results = scraper.get_videos([VIDEO_ID, "2", "3"])

    assert next(results).ok
    with pytest.raises(TooManyBlocksError, match="keeps refusing"):
        next(results)
    assert page_url("3") not in tiktok.urls()


def test_get_videos_without_pauses_raises_the_first_block(
    tiktok: FakeTikTok, sleeps: list[float]
) -> None:
    tiktok.page("1", "", status=403)
    scraper = scraper_with(tiktok, sleeps, RetryPolicy(max_cooldowns=0))
    with scraper, pytest.raises(BlockedError, match="HTTP 403"):
        next(scraper.get_videos(["1", "2"]))
    assert sleeps == []


def test_get_videos_stops_after_failures_in_a_row(
    tiktok: FakeTikTok, sleeps: list[float]
) -> None:
    for video_id in ("1", "2", "4", "5", "6"):
        tiktok.page(video_id, "<html></html>")
    tiktok.page("3", unavailable_page(10204, "item doesn't exist"))
    tiktok.page("7", video_page(make_item()))
    # A video that cannot be shown starts the count anew; an invalid link
    # neither counts nor starts it anew.
    inputs = ["1", "2", "3", "4", "nope", "5", "6", "7"]

    with scraper_with(tiktok, sleeps, RetryPolicy(max_failures=3)) as scraper:
        results = scraper.get_videos(inputs)
        statuses = [next(results).status for _ in range(7)]
        with pytest.raises(TooManyFailuresError, match="3 videos") as caught:
            next(results)
    assert isinstance(caught.value, StoppedError)

    assert statuses == [
        "failed",
        "failed",
        "unavailable",
        "failed",
        "failed",
        "failed",
        "failed",
    ]
    assert isinstance(caught.value.__cause__, PageStructureError)
    assert page_url("7") not in tiktok.urls()


def test_get_videos_failures_at_the_end_do_not_raise(
    tiktok: FakeTikTok, sleeps: list[float]
) -> None:
    tiktok.page("1", "<html></html>")
    with scraper_with(tiktok, sleeps, RetryPolicy(max_failures=1)) as scraper:
        assert [result.status for result in scraper.get_videos(["1"])] == ["failed"]


def test_get_videos_can_go_on_despite_failures(
    tiktok: FakeTikTok, sleeps: list[float]
) -> None:
    tiktok.page("1", "<html></html>")
    policy = RetryPolicy(max_failures=None)
    with scraper_with(tiktok, sleeps, policy) as scraper:
        results = list(scraper.get_videos(["1"] * 10))
    assert len(results) == 10


def test_pacing() -> None:
    now = [100.0]
    waits: list[float] = []

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        now[0] += seconds

    tiktok = FakeTikTok()
    tiktok.page(VIDEO_ID, video_page(make_item()))
    with TikTokScraper(
        delay=2,
        jitter=0,
        transport=httpx.MockTransport(tiktok),
    ) as scraper:
        scraper._sleep = sleep
        scraper._clock = lambda: now[0]
        scraper.get_video(VIDEO_ID)  # first request: no wait
        now[0] += 0.5  # time spent elsewhere counts towards the delay
        scraper.get_video(VIDEO_ID)
    assert waits == [pytest.approx(1.5)]


def test_jitter_varies_the_interval() -> None:
    scraper = TikTokScraper(delay=10, jitter=0.3)
    scraper._clock = lambda: 0.0
    scraper._pace()
    assert 7 <= scraper._next_page_at <= 13
    scraper.close()


@pytest.mark.parametrize(("delay", "jitter"), [(-1, 0), (1, -0.1), (1, 1)])
def test_invalid_pacing_settings(delay: float, jitter: float) -> None:
    with pytest.raises(ValueError, match="must"):
        TikTokScraper(delay=delay, jitter=jitter)


def test_get_caption(scraper: TikTokScraper, tiktok: FakeTikTok) -> None:
    tiktok.page(VIDEO_ID, video_page(with_caption(make_item())))
    tiktok.answer(
        CAPTION_URL,
        (200, "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nHallo\n", {}),
    )
    video = scraper.get_video(VIDEO_ID)

    caption = scraper.get_caption(video)

    assert caption is not None
    assert caption.language == "deu-DE"
    assert caption.is_auto_generated is True
    assert caption.text == "Hallo"


def test_get_caption_without_caption_makes_no_request(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    video = scraper.get_video(VIDEO_ID)
    count = len(tiktok.requests)
    assert scraper.get_caption(video) is None
    assert len(tiktok.requests) == count


def test_list_media(scraper: TikTokScraper, tiktok: FakeTikTok) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.page("2", video_page(make_slideshow(id="2")))
    assert scraper.list_media(scraper.get_video(VIDEO_ID))[0].name == "play"
    kinds = [source.kind for source in scraper.list_media(scraper.get_video("2"))]
    assert kinds == ["image", "image", "audio"]


def test_download_video(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.file(PLAY_URL, b"video-bytes", "video/mp4")
    video = scraper.get_video(VIDEO_ID)

    saved = scraper.download_media(video, tmp_path / "out")

    path = tmp_path / "out" / f"{VIDEO_ID}.mp4"
    assert saved.paths == [path]
    assert path.read_bytes() == b"video-bytes"
    assert saved.size_bytes == len(b"video-bytes")
    assert saved.is_slideshow is False
    assert saved.files[0].source.name == "play"
    assert tiktok.requests[-1].headers["referer"] == video.url
    assert sorted(p.name for p in path.parent.iterdir()) == [path.name]


def test_download_with_a_non_ascii_username(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    item = make_item()
    item["author"]["uniqueId"] = "some\u2013one"
    tiktok.page(VIDEO_ID, video_page(item))
    tiktok.file(PLAY_URL, b"video-bytes", "video/mp4")
    video = scraper.get_video(VIDEO_ID)

    scraper.download_media(video, tmp_path / "out")

    referer = tiktok.requests[-1].headers["referer"]
    assert referer == f"https://www.tiktok.com/@some%E2%80%93one/video/{VIDEO_ID}"


def test_download_watermarked(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.file(DOWNLOAD_URL, b"wm", "video/mp4")
    saved = scraper.download_media(
        scraper.get_video(VIDEO_ID), tmp_path, watermark=True
    )
    assert saved.files[0].source.name == "download"


def test_download_chosen_source(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    video = scraper.get_video(VIDEO_ID)
    hd = scraper.list_media(video)[1]
    tiktok.file(hd.url, b"hd", "video/mp4")
    saved = scraper.download_media(video, tmp_path, source=hd)
    assert saved.files[0].source == hd


@pytest.mark.parametrize(
    "source",
    [
        MediaSource(kind="image", url="https://x.example/a.jpg", name="image"),
        MediaSource(kind="video", url="https://x.example/other.mp4", name="play"),
    ],
)
def test_download_rejects_a_source_of_another_video(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
    source: MediaSource,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    video = scraper.get_video(VIDEO_ID)
    with pytest.raises(ValueError, match="not one of the streams"):
        scraper.download_media(video, tmp_path / "out", source=source)
    assert not (tmp_path / "out").exists()


def test_download_slideshow(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_slideshow()))
    tiktok.file("https://p16.tiktokcdn.example/1.jpeg", b"one", "image/jpeg")
    tiktok.file("https://p16.tiktokcdn.example/2.webp", b"two", "image/webp")
    tiktok.file("https://sf16.tiktokcdn.example/music.mp3", b"tune", "audio/mpeg")

    saved = scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path)

    folder = tmp_path / VIDEO_ID
    assert saved.is_slideshow is True
    assert saved.paths == [
        folder / f"{VIDEO_ID}_01.jpg",
        folder / f"{VIDEO_ID}_02.webp",
        folder / f"{VIDEO_ID}_audio.mp3",
    ]
    assert [saved_file.kind for saved_file in saved.files] == [
        "image",
        "image",
        "audio",
    ]
    assert (folder / f"{VIDEO_ID}_02.webp").read_bytes() == b"two"


def test_slideshow_ignores_watermark(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_slideshow()))
    tiktok.file("https://p16.tiktokcdn.example/1.jpeg", b"one", "image/jpeg")
    tiktok.file("https://p16.tiktokcdn.example/2.webp", b"two", "image/webp")
    tiktok.file("https://sf16.tiktokcdn.example/music.mp3", b"tune", "audio/mpeg")
    video = scraper.get_video(VIDEO_ID)
    saved = scraper.download_media(video, tmp_path, watermark=True)
    assert len(saved.files) == 3


def test_slideshow_rejects_source(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_slideshow()))
    video = scraper.get_video(VIDEO_ID)
    with pytest.raises(ValueError, match="not to slideshows"):
        scraper.download_media(video, tmp_path, source=scraper.list_media(video)[0])


def test_slideshow_without_images(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item(imagePost={"images": [{}]})))
    with pytest.raises(MediaError, match="no images"):
        scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path)


def test_download_too_large_leaves_no_file(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.file(PLAY_URL, b"x" * 100, "video/mp4")
    with pytest.raises(MediaError, match="larger than 10 bytes"):
        scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path, max_bytes=10)
    assert list(tmp_path.iterdir()) == []


def test_download_empty_file(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.file(PLAY_URL, b"", "video/mp4")
    with pytest.raises(MediaError, match="empty"):
        scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ((403, "", {}), BlockedError),
        ((410, "", {}), RequestError),
        ((500, "", {}), RequestError),
        (httpx.ReadTimeout("slow"), RequestError),
    ],
)
def test_download_failures_leave_no_file(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
    answer: tuple[int, str, dict[str, str]] | Exception,
    error: type[Exception],
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.answer(PLAY_URL, answer)
    with pytest.raises(error):
        scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_download_is_retried_after_a_server_error(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.answer(
        PLAY_URL, (500, "", {}), (200, b"video", {"content-type": "video/mp4"})
    )
    saved = scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path)
    assert saved.paths == [tmp_path / f"{VIDEO_ID}.mp4"]
    assert sleeps == [2.0]


def test_refused_download_raises_without_pausing(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.answer(PLAY_URL, (403, "", {}))
    with pytest.raises(BlockedError):
        scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path)
    assert sleeps == []


def test_caption_is_retried_after_a_server_error(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    sleeps: list[float],
) -> None:
    tiktok.page(VIDEO_ID, video_page(with_caption(make_item())))
    tiktok.answer(CAPTION_URL, (502, "", {}), (200, "WEBVTT\n", {}))
    caption = scraper.get_caption(scraper.get_video(VIDEO_ID))
    assert caption is not None
    assert sleeps == [2.0]


def test_download_with_metadata(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.file(PLAY_URL, b"video-bytes", "video/mp4")

    saved = scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path, metadata=True)

    metadata_file = tmp_path / f"{VIDEO_ID}.json"
    assert saved.metadata_file == metadata_file
    assert saved.paths == [tmp_path / f"{VIDEO_ID}.mp4", metadata_file]
    assert saved.size_bytes == len(b"video-bytes")
    data = json.loads(metadata_file.read_text(encoding="utf-8"))
    assert data["id"] == VIDEO_ID
    assert data["raw"]["id"] == VIDEO_ID
    assert data["files"] == [
        {
            "name": f"{VIDEO_ID}.mp4",
            "kind": "video",
            "size_bytes": 11,
            "source": "play",
            "codec": "h264",
            "width": 576,
            "height": 1024,
            "watermarked": False,
        },
    ]
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        f"{VIDEO_ID}.json",
        f"{VIDEO_ID}.mp4",
    ]


def test_slideshow_metadata_goes_into_its_folder(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_slideshow()))
    tiktok.file("https://p16.tiktokcdn.example/1.jpeg", b"one", "image/jpeg")
    tiktok.file("https://p16.tiktokcdn.example/2.webp", b"two", "image/webp")
    tiktok.file("https://sf16.tiktokcdn.example/music.mp3", b"tune", "audio/mpeg")

    saved = scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path, metadata=True)

    assert saved.metadata_file == tmp_path / VIDEO_ID / f"{VIDEO_ID}.json"
    data = json.loads(saved.metadata_file.read_text(encoding="utf-8"))
    assert [entry["name"] for entry in data["files"]] == [
        f"{VIDEO_ID}_01.jpg",
        f"{VIDEO_ID}_02.webp",
        f"{VIDEO_ID}_audio.mp3",
    ]


def test_no_metadata_file_when_the_media_fails(
    scraper: TikTokScraper,
    tiktok: FakeTikTok,
    tmp_path: Path,
) -> None:
    tiktok.page(VIDEO_ID, video_page(make_item()))
    tiktok.answer(PLAY_URL, (410, "", {}))
    with pytest.raises(RequestError):
        scraper.download_media(scraper.get_video(VIDEO_ID), tmp_path, metadata=True)
    assert list(tmp_path.iterdir()) == []
