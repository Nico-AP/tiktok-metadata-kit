"""Command-line tool ``tiktok-kit``.

Examples::

    tiktok-kit videos https://www.tiktok.com/@user/video/7470493179767344430
    tiktok-kit videos --file links.txt --output videos.csv --captions
    tiktok-kit download --file links.txt --folder downloads --captions

Run ``tiktok-kit --help`` or ``tiktok-kit <command> --help`` for all options.
"""

import argparse
import csv
import json
import logging
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, TextIO

from tiktok_metadata_kit import __version__
from tiktok_metadata_kit.scraper import (
    ScraperError,
    StoppedError,
    TikTokScraper,
    Video,
    VideoResult,
    VideoUnavailableError,
    parse_video_id,
)
from tiktok_metadata_kit.scraper import config as scraper_config

VIDEO_COLUMNS = (
    "input",
    "video_id",
    "status",
    "error",
    "unavailable_reason",
    "url",
    "description",
    "created_at",
    "duration",
    "author_username",
    "author_nickname",
    "author_id",
    "author_verified",
    "music_title",
    "music_author",
    "music_is_original",
    "hashtags",
    "views",
    "likes",
    "comments",
    "shares",
    "saves",
    "reposts",
    "is_slideshow",
    "is_ad",
    "language",
    "location",
    "has_caption",
    "caption_file",
)

DOWNLOAD_COLUMNS = (
    "input",
    "video_id",
    "status",
    "error",
    "unavailable_reason",
    "files",
    "size_bytes",
    "source",
    "caption_file",
)


def _say(message: str) -> None:
    """Progress and summary lines go to stderr, so stdout stays clean."""
    sys.stderr.write(message + "\n")


def read_inputs(values: Sequence[str], file: Path | None) -> list[str]:
    """Collect video IDs/links from the command line and from a file.

    In the file, each line holds one ID or link. Lines starting with ``#``
    are skipped. For CSV/TSV files the first cell holding an ID or link is
    used, and a first line without any (a header) is skipped.
    """
    inputs = [value for value in values if value.strip()]
    if file is None:
        return inputs

    lines = file.read_text(encoding="utf-8-sig").splitlines()
    for number, line in enumerate(lines):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        cells = [cell.strip().strip('"') for cell in _split_cells(text)]
        found = next((cell for cell in cells if _is_video(cell)), None)
        if found is not None:
            inputs.append(found)
        elif number > 0 or len(cells) == 1:
            inputs.append(text)  # reported as failed, so it isn't lost silently
    return inputs


def _split_cells(text: str) -> list[str]:
    for separator in ("\t", ";", ","):
        if separator in text:
            return text.split(separator)
    return [text]


def _is_video(value: str) -> bool:
    try:
        parse_video_id(value)
    except ScraperError:
        return False
    return True


def _unavailable_reason(result: VideoResult) -> str:
    if isinstance(result.error, VideoUnavailableError):
        return f"{result.error.reason} ({result.error.status_code})"
    return ""


def video_row(result: VideoResult, caption_file: str = "") -> dict[str, Any]:
    """One CSV row of the ``videos`` command."""
    row: dict[str, Any] = dict.fromkeys(VIDEO_COLUMNS, "")
    row.update(
        input=result.input,
        video_id=result.video_id or "",
        status=result.status,
        error=str(result.error) if result.error else "",
        unavailable_reason=_unavailable_reason(result),
        caption_file=caption_file,
    )
    video = result.video
    if video is not None:
        row.update(
            url=video.url,
            description=video.description,
            created_at=video.created_at.isoformat() if video.created_at else "",
            duration=video.duration,
            author_username=video.author.username,
            author_nickname=video.author.nickname,
            author_id=video.author.id,
            author_verified=video.author.verified,
            music_title=video.music.title,
            music_author=video.music.author,
            music_is_original=video.music.is_original,
            hashtags=", ".join(video.hashtags),
            views=video.stats.views,
            likes=video.stats.likes,
            comments=video.stats.comments,
            shares=video.stats.shares,
            saves=video.stats.saves,
            reposts=video.stats.reposts,
            is_slideshow=video.is_slideshow,
            is_ad=video.is_ad,
            language=video.language,
            location=video.location,
            has_caption=video.has_caption,
        )
    return {key: "" if value is None else value for key, value in row.items()}


def _save_caption(scraper: TikTokScraper, video: Video, folder: Path) -> str:
    """Save the video's caption as ``<id>.vtt``; returns the path or ``""``."""
    if not video.has_caption:
        return ""
    try:
        caption = scraper.get_caption(video)
    except ScraperError as e:
        _say(f"    caption could not be downloaded: {e}")
        return ""
    if caption is None:
        return ""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{video.id}.vtt"
    path.write_text(caption.vtt, encoding="utf-8")
    return str(path)


def _results(scraper: TikTokScraper, inputs: list[str]) -> Iterator[VideoResult]:
    """The videos' results, with progress shown as they arrive."""
    for number, result in enumerate(scraper.get_videos(inputs), 1):
        label = result.video_id or result.input
        _say(f"[{number}/{len(inputs)}] {label}: {result.status}")
        yield result


def _say_stopped(error: ScraperError, counts: dict[str, int], total: int) -> None:
    remaining = total - sum(counts.values())
    _say(f"Stopped: {error}")
    _say(f"Run again later with the remaining {remaining} video(s).")


def _summary(counts: dict[str, int]) -> None:
    parts = [f"{status}: {count}" for status, count in counts.items() if count]
    _say("Done. " + (", ".join(parts) if parts else "No videos given."))


def run_videos(args: argparse.Namespace) -> int:
    """Run ``tiktok-kit videos``: save each video's details to a CSV or JSON file.

    Returns:
        The exit code: 1 if the run stopped before the end, else 0.
    """
    inputs = read_inputs(args.videos, args.file)
    output: Path = args.output
    as_json = output.suffix.lower() in {".json", ".jsonl"}
    captions_folder = output.parent / f"{output.stem}_captions"
    counts = dict.fromkeys(("ok", "unavailable", "failed"), 0)
    stopped = False
    output.parent.mkdir(parents=True, exist_ok=True)
    with (
        TikTokScraper(delay=args.delay) as scraper,
        output.open("w", newline="", encoding="utf-8") as handle,
    ):
        writer = None if as_json else _csv_writer(handle, VIDEO_COLUMNS)
        try:
            for result in _results(scraper, inputs):
                counts[result.status] += 1
                caption_file = ""
                if args.captions and result.video is not None:
                    caption_file = _save_caption(scraper, result.video, captions_folder)
                row = video_row(result, caption_file)
                if writer is None:
                    row["raw"] = result.video.raw if result.video else None
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                else:
                    writer.writerow(row)
                handle.flush()
        except StoppedError as e:
            _say_stopped(e, counts, len(inputs))
            stopped = True
    _summary(counts)
    _say(f"Saved to {output}")
    return 1 if stopped else 0


def run_download(args: argparse.Namespace) -> int:
    """Run ``tiktok-kit download``: save each video's media and a report.

    Returns:
        The exit code: 1 if the run stopped before the end, else 0.
    """
    inputs = read_inputs(args.videos, args.file)
    folder: Path = args.folder
    folder.mkdir(parents=True, exist_ok=True)
    report = folder / "report.csv"
    counts = dict.fromkeys(("ok", "unavailable", "failed"), 0)
    stopped = False
    with (
        TikTokScraper(delay=args.delay) as scraper,
        report.open("w", newline="", encoding="utf-8") as handle,
    ):
        writer = _csv_writer(handle, DOWNLOAD_COLUMNS)
        try:
            for result in _results(scraper, inputs):
                row = _download_row(scraper, result, folder, args)
                counts[row["status"]] += 1
                writer.writerow(row)
                handle.flush()
        except StoppedError as e:
            _say_stopped(e, counts, len(inputs))
            stopped = True
    _summary(counts)
    _say(f"Files saved in {folder}; overview in {report}")
    return 1 if stopped else 0


def _download_row(
    scraper: TikTokScraper,
    result: VideoResult,
    folder: Path,
    args: argparse.Namespace,
) -> dict[str, Any]:
    """Download one video's media (and caption); returns its report row."""
    row: dict[str, Any] = dict.fromkeys(DOWNLOAD_COLUMNS, "")
    row.update(
        input=result.input,
        video_id=result.video_id or "",
        status=result.status,
        error=str(result.error) if result.error else "",
        unavailable_reason=_unavailable_reason(result),
    )
    if result.video is None:
        return row
    try:
        saved = scraper.download_media(
            result.video,
            folder,
            watermark=args.watermark,
        )
    except ScraperError as e:
        row.update(status="failed", error=f"Download failed: {e}")
        _say(f"    download failed: {e}")
    else:
        row.update(
            files=" ".join(str(path) for path in saved.paths),
            size_bytes=saved.size_bytes,
            source=saved.files[0].source.name if saved.files else "",
        )
    if args.captions:
        row["caption_file"] = _save_caption(scraper, result.video, folder)
    return row


def _csv_writer(handle: TextIO, columns: Sequence[str]) -> csv.DictWriter:
    writer = csv.DictWriter(handle, fieldnames=list(columns))
    writer.writeheader()
    return writer


def build_parser() -> argparse.ArgumentParser:
    """Define the command line: the commands, their options and help texts."""
    parser = argparse.ArgumentParser(
        prog="tiktok-kit",
        description="Get public TikTok video data and media from tiktok.com.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    def add_common(command: argparse.ArgumentParser) -> None:
        command.add_argument(
            "videos",
            nargs="*",
            metavar="video",
            help="Video IDs or links (any number).",
        )
        command.add_argument(
            "-f",
            "--file",
            type=Path,
            help="A text or CSV file with one video ID or link per line.",
        )
        command.add_argument(
            "--delay",
            type=float,
            default=scraper_config.DEFAULT_DELAY,
            help="Average seconds between two videos (default: %(default)s).",
        )
        command.add_argument(
            "--captions",
            action="store_true",
            help="Also save each video's caption (transcript) as a .vtt file.",
        )

    videos = commands.add_parser(
        "videos",
        help="Save video information to a CSV or JSON Lines file.",
        description=(
            "Save information about videos (description, author, views, "
            "likes, ...). The file type follows the name: .csv for a "
            "spreadsheet, .jsonl for JSON Lines that also contain all raw "
            "data from TikTok."
        ),
    )
    add_common(videos)
    videos.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("videos.csv"),
        help="Where to save the information (default: %(default)s).",
    )
    videos.set_defaults(run=run_videos)

    download = commands.add_parser(
        "download",
        help="Download videos and slideshows.",
        description=(
            "Download videos (as <id>.mp4) and slideshows (as a folder <id> "
            "with the images and the music). An overview of what was saved "
            "is written to report.csv in the same folder."
        ),
    )
    add_common(download)
    download.add_argument(
        "--folder",
        type=Path,
        default=Path("downloads"),
        help="Where to save the files (default: %(default)s).",
    )
    download.add_argument(
        "--watermark",
        action="store_true",
        help="Save TikTok's download file with watermark instead of the clean video.",
    )
    download.set_defaults(run=run_download)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point of the ``tiktok-kit`` command.

    Args:
        argv: The arguments, without the program name. ``None`` reads them
            from the command line.

    Returns:
        The exit code: 0 on success, 1 if the run stopped before the end
        (e.g. because TikTok kept refusing it) and 130 if interrupted.
        Invalid arguments exit right away with code 2.
    """
    # Show the scraper's notices, e.g. about pauses, among the progress.
    logging.basicConfig(level=logging.WARNING, format="    %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.videos and args.file is None:
        parser.error("give at least one video ID or link, or --file")
    if args.file is not None and not args.file.is_file():
        parser.error(f"file not found: {args.file}")
    try:
        return args.run(args)
    except KeyboardInterrupt:
        _say("Interrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
