# Command-line guide

Installing the package adds the command `tiktok-kit` through which you can use the
[scraper](scraper.md) (no account or API access needed). It has two
commands: `videos` saves information about videos to a file, and `download`
saves their media.

## How to use it

### Precondition: A list of videos to scrape

Both commands take video IDs or links:

```bash
tiktok-kit videos 7470493179767344430 https://www.tiktok.com/@user/video/7470493179767344431
# or
tiktok-kit download 7470493179767344430 https://www.tiktok.com/@user/video/7470493179767344431
```

If you want to scrape many videos, put them in a file and pass it with `--file`: 

```bash
tiktok-kit videos --file links.txt
```

The file can be a text file with one ID or link per line, or a CSV file with a 
column of links. Empty lines and lines starting with `#` are skipped, and so is 
a CSV header. E.g. `links.txt`:

```txt
7470493179767344430
7470493179767344431
# 7470493179767344432 - is ignored

https://www.tiktok.com/@user/video/7470493179767344433
https://www.tiktok.com/@user/video/7470493179767344434
```

### Download metadata only

To only download video metadata without the media file, use `tiktok-kit videos`:

```bash
tiktok-kit videos --file links.txt --output videos.csv
```

This writes one row per video to the file given in `--output`, including
the videos that didn't work, so the file accounts for every input. Each row
has:

- **How it went:** `input` (the ID or link as given), `video_id`, `status`
  (`ok`, `unavailable` or `failed`), `error` and `unavailable_reason`.
- **The video's information:** link, description, posting time, length,
  author, sound, hashtags, views, likes, comments, shares, saves and reposts,
  whether it is a slideshow, an ad or labelled as AI-generated, its content
  category, language and country, whether it has a caption, and when it was
  scraped. The [field reference](fields.md) explains each of them.
- **`caption_file`:** where its caption was saved, with `--captions`.

Unavailable and failed videos have only the first group filled in.

The output-file's ending decides the format: `.csv` for a spreadsheet, `.jsonl` for
JSON Lines that also contain all raw data from TikTok, `.jsonl.gz` for the
same, compressed. By default, it saves to `videos.csv`. In JSON Lines, each
line holds the same values, with the video's information grouped under
`video` (and TikTok's complete data under `video.raw`).

With `--captions`, each video's caption is also saved as `<id>.vtt` in a
folder next to the output file (`videos_captions/` for `videos.csv`).

### Download media

To download the media files, use `tiktok-kit download`:

```bash
tiktok-kit download --file links.txt --folder downloads --captions --metadata
```

Videos are saved as `<id>.mp4`, slideshows as a folder `<id>/` with the images
and the music. The command also writes `report.csv` to the folder, listing
what was saved for each video.

#### Options

| Option        | Effect                                                          |
|---------------|-----------------------------------------------------------------|
| `--folder`    | Where to save the files (default: `downloads`)                  |
| `--captions`  | Also save each video's caption as `<id>.vtt`                    |
| `--metadata`  | Also save each video's information as `<id>.json`               |
| `--watermark` | Save TikTok's download file with watermark, not the clean video |


#### What `report.csv` contains

One row per video, including the ones that didn't work, so the report
accounts for every input. It's written as the run goes, so an interrupted
run keeps the rows so far.

| Column               | Content                                                                                                                                                                               |
|----------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `input`              | The ID or link as given                                                                                                                                                               |
| `video_id`           | The video ID                                                                                                                                                                          |
| `status`             | `ok`, `unavailable` (deleted, private, ...) or `failed`. A video whose download failed is `failed`                                                                                    |
| `error`              | What went wrong; starts with `Download failed:` if the video was found but its files couldn't be saved                                                                                |
| `unavailable_reason` | Why TikTok won't show the video, e.g. `private (10216)`, with TikTok's status code                                                                                                    |
| `files`              | The paths of the saved files, separated by spaces; the `<id>.json` file last, with `--metadata`                                                                                       |
| `size_bytes`         | Total size of the media files, without the `.json` file                                                                                                                               |
| `source`             | Which of TikTok's files was saved: `play` (the web player's stream), `bitrate:...` (one of several qualities), `download` (with watermark, for `--watermark`) or `image` (slideshows) |
| `caption_file`       | Where the caption was saved, with `--captions`; empty if the video has none                                                                                                           |

The report doesn't hold the videos' information (description, views, ...).
Add `--metadata` for an `<id>.json` file per video, or run `tiktok-kit videos`
on the same list.

## Pace and stopping

Both commands wait about one second between videos; change it with
`--delay 2`. When TikTok refuses requests, the tool pauses and tries again.
It stops if TikTok keeps refusing or five videos in a row fail, and says how
many videos remain: run it again later with those.

Progress goes to stderr. The exit code is 0 when all videos were handled
(also if some were unavailable), 1 when the run stopped early and 130 when
interrupted.

`tiktok-kit --help` and `tiktok-kit <command> --help` list all options.
