"""Saving the information about videos to a file: CSV or JSON Lines.

Only the information (description, author, stats, TikTok's data) is saved,
not the media files; :meth:`TikTokScraper.download_media` saves those.

Example::

    from tiktok_metadata_kit.scraper import TikTokScraper, save_metadata

    with TikTokScraper() as scraper:
        save_metadata(scraper.get_videos(links), "videos.jsonl")

The file's name decides the format:

* ``.csv``: one row per video with the most useful fields, for
  spreadsheets. TikTok's complete data is left out.
* ``.jsonl``: one JSON object per line and video, including TikTok's
  complete data. ``.jsonl.gz`` writes the same, compressed.
"""

import csv
import gzip
import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Literal, Self, TextIO

from .exceptions import VideoUnavailableError
from .models import Video, VideoResult

FileFormat = Literal["csv", "jsonl", "jsonl.gz"]

# The columns of a CSV file, in order.
CSV_COLUMNS = (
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
    "is_ai_generated",
    "diversification_id",
    "diversification_labels",
    "language",
    "location",
    "has_caption",
    "scraped_at",
)


def file_format(path: str | Path) -> FileFormat:
    """The format a file name stands for.

    Raises:
        ValueError: The name does not end in ``.csv``, ``.jsonl`` or
            ``.jsonl.gz``.
    """
    name = Path(path).name.lower()
    for suffix in ("jsonl.gz", "jsonl", "csv"):
        if name.endswith(f".{suffix}"):
            return suffix
    msg = f"Unknown file type: {path}. Use a name ending in .csv, .jsonl or .jsonl.gz."
    raise ValueError(msg)


class MetadataWriter:
    """Writes the information about videos to a file, one at a time.

    Saves the information only, not the media files; see
    :meth:`TikTokScraper.download_media` for those.

    Each video is on disk as soon as :meth:`write` returns, so nothing is
    lost if a long run is interrupted. An existing file is replaced.

    Example::

        with MetadataWriter("videos.csv") as writer:
            for result in scraper.get_videos(links):
                writer.write(result)

    If you only want the file and don't need to further process each
    result, the function :func:`save_metadata` in this module does the same
    in one line.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        include_raw: bool = True,
        extra_columns: Sequence[str] = (),
    ) -> None:
        """Open the file for writing.

        Args:
            path: The file; its name decides the format (see
                :func:`file_format`). Missing folders are created.
            include_raw: Save TikTok's complete video data too. JSON Lines
                only; CSV files never include it.
            extra_columns: Names of further values to save with each video,
                passed to :meth:`write`, e.g. ``("caption_file",)``.

        Raises:
            ValueError: The file name has an unknown ending.
        """
        self.path = Path(path)
        self.format = file_format(self.path)
        self.include_raw = include_raw
        self.extra_columns = tuple(extra_columns)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle: TextIO
        if self.format == "jsonl.gz":
            self._handle = gzip.open(self.path, "wt", encoding="utf-8")  # noqa: SIM115
        else:
            self._handle = self.path.open("w", encoding="utf-8", newline="")
        self._csv: csv.DictWriter[str] | None = None
        if self.format == "csv":
            self._csv = csv.DictWriter(
                self._handle, fieldnames=[*CSV_COLUMNS, *self.extra_columns]
            )
            self._csv.writeheader()

    def write(self, item: VideoResult | Video, **extra: Any) -> None:  # noqa: ANN401
        """Save one video, or one result of :meth:`TikTokScraper.get_videos`.

        Results that did not work are saved too, with their status and
        error, so the file accounts for every input.

        Args:
            item: The video or result.
            **extra: Values for the ``extra_columns``.

        Raises:
            ValueError: A value was given for a column that was not named
                in ``extra_columns``.
        """
        unknown = set(extra) - set(self.extra_columns)
        if unknown:
            msg = f"Not in extra_columns: {', '.join(sorted(unknown))}"
            raise ValueError(msg)
        result = _as_result(item)
        if self._csv is not None:
            self._csv.writerow({**csv_row(result), **extra})
        else:
            record = json_record(result, include_raw=self.include_raw)
            record.update(extra)
            self._handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._handle.flush()

    def close(self) -> None:
        """Finish the file."""
        self._handle.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


def save_metadata(
    items: Iterable[VideoResult | Video],
    path: str | Path,
    *,
    include_raw: bool = True,
) -> Path:
    """Save the information about videos to a file.

    Takes videos or the results of :meth:`TikTokScraper.get_videos`.

    Saves the information only, not the media files; see
    :meth:`TikTokScraper.download_media` for those.

    Each video is written as soon as it arrives. See :class:`MetadataWriter`
    to do something else with each result along the way.

    Args:
        items: Videos or results.
        path: The file; its name decides the format: ``.csv``, ``.jsonl``
            or ``.jsonl.gz``. An existing file is replaced.
        include_raw: Save TikTok's complete video data too (JSON Lines
            only).

    Returns:
        The file's path.

    Raises:
        ValueError: The file name has an unknown ending.
    """
    with MetadataWriter(path, include_raw=include_raw) as writer:
        for item in items:
            writer.write(item)
    return writer.path


def csv_row(result: VideoResult) -> dict[str, Any]:
    """One row of a CSV file: the result's status and the video's fields."""
    row: dict[str, Any] = dict.fromkeys(CSV_COLUMNS, "")
    row.update(result_fields(result))
    video = result.video
    if video is not None:
        data = video.to_dict()
        row.update(
            {key: data[key] for key in CSV_COLUMNS if key in data},
            hashtags=", ".join(video.hashtags),
            diversification_labels=", ".join(video.diversification_labels),
            **{f"author_{key}": value for key, value in data["author"].items()},
            **{f"music_{key}": value for key, value in data["music"].items()},
            **data["stats"],
        )
        row = {key: row[key] for key in CSV_COLUMNS}
    return {key: "" if value is None else value for key, value in row.items()}


def json_record(result: VideoResult, *, include_raw: bool = True) -> dict[str, Any]:
    """One line of a JSON Lines file: the result's status and the video."""
    record = result_fields(result)
    video = result.video
    record["video"] = video.to_dict(include_raw=include_raw) if video else None
    return record


def result_fields(result: VideoResult) -> dict[str, Any]:
    """The fields every saved result has: input, ID, status and error."""
    reason = ""
    if isinstance(result.error, VideoUnavailableError):
        reason = f"{result.error.reason} ({result.error.status_code})"
    return {
        "input": result.input,
        "video_id": result.video_id,
        "status": result.status,
        "error": str(result.error) if result.error else None,
        "unavailable_reason": reason or None,
    }


def _as_result(item: VideoResult | Video) -> VideoResult:
    if isinstance(item, Video):
        return VideoResult(input=item.id, video_id=item.id, status="ok", video=item)
    return item
