"""Shared helpers for scraper tests: fake TikTok pages and a fake network."""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from tiktok_metadata_kit.scraper import TikTokScraper

VIDEO_ID = "7470493179767344430"
PLAY_URL = "https://v16.tiktokcdn.example/play.mp4"
DOWNLOAD_URL = "https://v16.tiktokcdn.example/download.mp4"
CAPTION_URL = "https://v16.tiktokcdn.example/caption.vtt"


def make_item(**overrides: Any) -> dict[str, Any]:  # noqa: ANN401
    """A video's ``itemStruct`` as found on a page, reduced to what is used."""
    item: dict[str, Any] = {
        "id": VIDEO_ID,
        "desc": "Hello #world",
        "createTime": "1739359756",
        "author": {
            "id": "107955",
            "uniqueId": "someone",
            "nickname": "Some One",
            "verified": True,
        },
        "music": {
            "id": "1",
            "title": "original sound",
            "authorName": "Some One",
            "original": True,
            "playUrl": "https://sf16.tiktokcdn.example/music.mp3",
        },
        "challenges": [{"id": "9", "title": "world"}],
        "stats": {"playCount": 1000, "diggCount": 10},
        "statsV2": {
            "playCount": "1234",
            "diggCount": "56",
            "commentCount": "7",
            "shareCount": "8",
            "collectCount": "9",
            "repostCount": "0",
        },
        "isAd": False,
        "IsAigc": True,
        "diversificationId": 10045,
        "diversificationLabels": ["Movies & TV works", "Entertainment"],
        "textLanguage": "en",
        "locationCreated": "DE",
        "video": {
            "duration": 19,
            "width": 576,
            "height": 1024,
            "size": 2500,
            "codecType": "h264",
            "playAddr": PLAY_URL,
            "downloadAddr": DOWNLOAD_URL,
            "bitrateInfo": [
                {
                    "GearName": "adapt_lowest_1080_1",
                    "CodecType": "h265_hvc1",
                    "PlayAddr": {
                        "UrlList": ["https://v16.tiktokcdn.example/1080.mp4"],
                        "DataSize": 1800,
                        "Width": 1080,
                        "Height": 1920,
                    },
                },
                {
                    "GearName": "normal_540_0",
                    "CodecType": "h264",
                    "PlayAddr": {
                        "UrlList": ["https://v16.tiktokcdn.example/540.mp4"],
                        "DataSize": 2400,
                        "Width": 576,
                        "Height": 1024,
                    },
                },
                {
                    "GearName": "vvc",
                    "CodecType": "bytevc2",
                    "PlayAddr": {"UrlList": ["https://v16.tiktokcdn.example/vvc.mp4"]},
                },
            ],
            "claInfo": {"captionInfos": []},
        },
    }
    item.update(overrides)
    return item


def make_slideshow(**overrides: Any) -> dict[str, Any]:  # noqa: ANN401
    item = make_item(
        imagePost={
            "images": [
                {
                    "imageURL": {"urlList": ["https://p16.tiktokcdn.example/1.jpeg"]},
                    "imageWidth": 1080,
                    "imageHeight": 1440,
                },
                {
                    "imageURL": {"urlList": ["https://p16.tiktokcdn.example/2.webp"]},
                    "imageWidth": 1080,
                    "imageHeight": 1440,
                },
            ],
        },
    )
    item["video"] = {"duration": 0}
    item.update(overrides)
    return item


def with_caption(item: dict[str, Any]) -> dict[str, Any]:
    item["video"]["claInfo"] = {
        "captionInfos": [
            {
                "isOriginalCaption": False,
                "captionFormat": "webvtt",
                "url": "https://v16.tiktokcdn.example/translated.vtt",
                "language": "eng-US",
            },
            {
                "isOriginalCaption": True,
                "captionFormat": "webvtt",
                "url": CAPTION_URL,
                "language": "deu-DE",
                "isAutoGen": True,
            },
        ],
    }
    return item


def page_html(scope: dict[str, Any]) -> str:
    data = json.dumps({"__DEFAULT_SCOPE__": scope})
    return (
        "<html><head></head><body>"
        f'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">'
        f"{data}</script></body></html>"
    )


def video_page(item: dict[str, Any]) -> str:
    return page_html({"webapp.video-detail": {"itemInfo": {"itemStruct": item}}})


def unavailable_page(status_code: int, status_msg: str) -> str:
    return page_html(
        {"webapp.video-detail": {"statusCode": status_code, "statusMsg": status_msg}},
    )


Answer = tuple[int, str | bytes, dict[str, str]] | Exception


class FakeTikTok:
    """A programmable stand-in for tiktok.com and its file servers.

    :meth:`answer` sets what a URL returns: a sequence of
    ``(status, body, headers)`` tuples or exceptions, used one after the
    other; the last one is repeated. TikTok's main page answers with an empty
    page unless set otherwise. Every request is recorded in :attr:`requests`.
    """

    def __init__(self) -> None:
        self.routes: dict[str, list[Answer]] = {}
        self.requests: list[httpx.Request] = []
        self.answer("https://www.tiktok.com/", (200, "<html></html>", {}))

    def answer(self, url: str, *answers: Answer) -> None:
        self.routes[url] = list(answers)

    def page(self, video_id: str, html: str, status: int = 200) -> None:
        self.answer(
            f"https://www.tiktok.com/@tiktok/video/{video_id}", (status, html, {})
        )

    def file(self, url: str, body: bytes, content_type: str) -> None:
        self.answer(url, (200, body, {"content-type": content_type}))

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answers = self.routes.get(str(request.url))
        if not answers:
            return httpx.Response(404, text="not found")
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        status, body, headers = answer
        content = body.encode() if isinstance(body, str) else body
        return httpx.Response(status, content=content, headers=headers)

    def urls(self) -> list[str]:
        return [str(request.url) for request in self.requests]


@pytest.fixture
def tiktok() -> FakeTikTok:
    return FakeTikTok()


@pytest.fixture
def sleeps() -> list[float]:
    """The pauses the ``scraper`` fixture made, in seconds; none really wait."""
    return []


@pytest.fixture
def scraper(tiktok: FakeTikTok, sleeps: list[float]) -> Iterator[TikTokScraper]:
    scraper = TikTokScraper(delay=0, transport=httpx.MockTransport(tiktok))
    scraper._sleep = sleeps.append
    yield scraper
    scraper.close()
