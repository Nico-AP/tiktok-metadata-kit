# Scraper guide

The scraper reads public videos from tiktok.com, without an account or API
access: their information, their caption (transcript) and their media files.
It works with videos you already have the ID or link of; it does not search
TikTok. To find videos by user, hashtag or keyword, use the
[Research API client](research-api.md).

- [Use it responsibly](#use-it-responsibly)
- [One video](#one-video)
- [Many videos](#many-videos)
- [Errors](#errors)
- [Pace, retries and pauses](#pace-retries-and-pauses)
- [Media files](#media-files)
- [Save the information to a file](#save-the-information-to-a-file)

## Use it responsibly

The scraper reads public pages as a browser would. Make sure your use
complies with TikTok's terms and with data protection law: videos, captions
and profiles contain personal data. Keep the default pace, and collect only
what your project needs.

## One video

```python
from tiktok_metadata_kit.scraper import TikTokScraper

with TikTokScraper() as scraper:
    # An ID or a link both work.
    video = scraper.get_video("https://www.tiktok.com/@user/video/7470493179767344430")

    print(video.description)
    print(video.author.username, video.created_at, video.duration)
    print(video.stats.views, video.stats.likes, video.stats.comments)

    # The caption in the language spoken in the video, if TikTok has one.
    if video.has_caption:
        caption = scraper.get_caption(video)
        print(caption.text)

    # Save the video as downloads/<id>.mp4 (a slideshow as downloads/<id>/).
    saved = scraper.download_media(video, "downloads")
    print(saved.paths)
```

A `Video` has, among others: `description`, `author` (`username`,
`nickname`, `verified`), `music`, `hashtags`, `stats` (`views`, `likes`,
`comments`, `shares`, `saves`, `reposts`), `created_at`, `duration`,
`language`, `location`, `is_slideshow`, `is_ad` and `is_ai_generated`.
The [field reference](fields.md) lists them all and compares them with the
Research API.

Everything TikTok sent about the video is kept in `video.raw`, for fields
that have no attribute of their own. `video.scraped_at` says when the page
was loaded, i.e. when the `stats` were taken. `video.to_dict()` gives all
fields as a dictionary ready to save as JSON; `to_dict(include_raw=True)`
adds TikTok's complete data.

A `Caption` has `text` (plain text), `vtt` (the WebVTT file, with timings),
`language` and `is_auto_generated`.

## Many videos

`get_videos` handles a list and doesn't stop on a single problem. Each
result says whether it worked:

```python
for result in scraper.get_videos(["7470493179767344430", "https://www.tiktok.com/@user/video/..."]):
    if result.ok:
        print(result.video.description)
    else:
        print(result.input, result.status, result.error)
```

`status` is `"ok"`, `"unavailable"` (deleted, private, ...) or `"failed"`
(anything else). `get_videos` stops early only when going on is pointless,
with a `StoppedError`: when TikTok keeps refusing it (`TooManyBlocksError`)
or after five videos in a row failed (`TooManyFailuresError`).

## Errors

`get_video` raises an error instead. All of them can be caught with
`ScraperError`. A `StoppedError` means the scraper gave up on the whole run,
not on one video; its cause is the last request's error.

| Error                   | Meaning                                                                                                                                              |
|-------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------|
| `InvalidVideoError`     | Not a video ID or link. Short links (`vm.tiktok.com/...`) don't work: open them and copy the full link                                               |
| `VideoUnavailableError` | TikTok won't show the video. `reason` is `"not_found"`, `"private"`, `"unavailable"` or `"unknown"`; `status_code` and `status_msg` are TikTok's own |
| `BlockedError`          | TikTok refused a download, or a page while pausing is turned off                                                                                     |
| `RequestError`          | TikTok could not be reached; try again later                                                                                                         |
| `PageStructureError`    | The page didn't contain the video's data. If this happens for every video, TikTok changed its pages                                                  |
| `MediaError`            | A media file is not offered, too large or empty                                                                                                      |
| `TooManyBlocksError`    | A `StoppedError`: TikTok kept refusing to serve the scraper, also after pausing. Wait an hour or more                                                |
| `TooManyFailuresError`  | A `StoppedError`: `get_videos` gave up after several videos in a row failed                                                                          |

## Pace, retries and pauses

**Pace.** The scraper waits about one second between videos (±30%, so
requests are not perfectly regular). Change it with
`TikTokScraper(delay=2.0)`, and the variation with `jitter=`. Requesting
many videos quickly makes TikTok refuse requests sooner.

**Retries and pauses.** A request that fails because of network trouble or a
server error is tried again twice, after 2 and 4 seconds. When TikTok refuses
to serve the scraper, it gets fresh cookies and pauses before trying again:
1 minute, then 2, then 4. If TikTok still refuses, it gives up with
`TooManyBlocksError`. Pauses are reported through Python's `logging`. To
change these rules, pass a `RetryPolicy`:

```python
from tiktok_metadata_kit.scraper import RetryPolicy, TikTokScraper

scraper = TikTokScraper(retry=RetryPolicy(cooldown=120, max_cooldowns=5))
```

| Setting         | Default | Meaning                                                              |
|-----------------|---------|----------------------------------------------------------------------|
| `retries`       | `2`     | Tries again after network trouble or a server error                  |
| `retry_wait`    | `2.0`   | Seconds before the first retry; doubles each time                    |
| `cooldown`      | `60.0`  | Seconds of the first pause after a refusal; doubles each time        |
| `max_cooldown`  | `600.0` | Longest single pause, in seconds                                     |
| `max_cooldowns` | `3`     | Pauses before giving up with `TooManyBlocksError`                    |
| `max_failures`  | `5`     | Failed videos in a row before `get_videos` stops; `None` never stops |

`RetryPolicy(max_cooldowns=0)` turns pausing off: the first refusal raises
`BlockedError`.

## Media files

TikTok provides two versions of its videos: a clean one (as you see it in the app) 
and a watermarked one. 
By default, videos are saved *without* TikTok's watermark; pass
`watermark=True` for TikTok's own download file. `scraper.list_media(video)`
lists every file TikTok offers (qualities, codecs), and
`download_media(video, folder, source=...)` saves a specific one.
`max_bytes=` refuses files above a size. Download soon after getting the
video: the links expire, and they only work with the scraper that loaded the
video.

With `metadata=True`, `download_media` also saves the video's information as
`<id>.json` next to its media (inside the folder for a slideshow): all
fields, TikTok's complete data and which file came from where.

## Save the information to a file

The function `save_metadata` writes the information about videos, or about
the results of `get_videos`, to a file. It saves no media files;
`download_media` does that. The file's name decides the format:

```python
from tiktok_metadata_kit.scraper import TikTokScraper, save_metadata

with TikTokScraper() as scraper:
    save_metadata(scraper.get_videos(links), "videos.jsonl")
```

| Ending      | Format                                                           |
|-------------|------------------------------------------------------------------|
| `.csv`      | A spreadsheet: one row per video with the most useful fields     |
| `.jsonl`    | JSON Lines: one line per video, including TikTok's complete data |
| `.jsonl.gz` | The same, compressed; recommended for many videos                |

Every input gets a row or line, including the ones that didn't work, with
their status and error. Each video is written as soon as it arrives, so an
interrupted run keeps everything so far. To handle each result along the
way, use `MetadataWriter`:

```python
from tiktok_metadata_kit.scraper import MetadataWriter

with MetadataWriter("videos.csv") as writer:
    for result in scraper.get_videos(links):
        writer.write(result)
        if result.ok:
            scraper.download_media(result.video, "downloads")
```
