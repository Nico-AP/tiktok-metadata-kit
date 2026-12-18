# TikTok Metadata Kit

[![PyPI version](https://img.shields.io/pypi/v/tiktok-metadata-kit.svg)](https://pypi.org/project/tiktok-metadata-kit/)
[![Python versions](https://img.shields.io/pypi/pyversions/tiktok-metadata-kit.svg)](https://pypi.org/project/tiktok-metadata-kit/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Nico-AP/tiktok-metadata-kit/blob/main/LICENSE)
[![Tests](https://github.com/Nico-AP/tiktok-metadata-kit/actions/workflows/test.yml/badge.svg)](https://github.com/Nico-AP/tiktok-metadata-kit/actions/workflows/test.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25388189.svg)](https://doi.org/10.5281/zenodo.25388189)

A Python library and command-line tool for collecting TikTok video data for
research. Get the metadata TikTok provides for each video, such as its description,
author, statistics, hashtags and music, as well as its caption (transcript)
and the video files themselves.

The package offers two ways to get the data:

- a **scraper** that reads public videos from tiktok.com, with no account or
  API access needed;
- a client for TikTok's official **Research API**, for approved researchers.

## Which one do I need?

|                     | Scraper                                          | Research API client                                 |
|---------------------|--------------------------------------------------|-----------------------------------------------------|
| **Access**          | None                                             | An approved TikTok Research API application         |
| **Finds videos by** | Only IDs or links you already have               | User, hashtag, keyword, region, date, ...           |
| **You get**         | Video info, rounded stats, captions, media files | Video info, exact stats, transcripts, user profiles |
| **Speed**           | One video per request, one after another         | Up to 100 videos per request, within your quota     |
| **Use from**        | Python or the command line (`tiktok-kit`)        | Python                                              |

In short: use the Research API to **find** videos, and the scraper to get
**more about** videos you already know, including their files. The
[field reference](https://github.com/Nico-AP/tiktok-metadata-kit/blob/main/docs/fields.md) lists what each route gets, side by side.

## Install

```bash
pip install tiktok-metadata-kit
```

Requires Python 3.12 or later. This installs both the scraper and the
Research API client, and the command `tiktok-kit`.

## Scraper

Reads public videos from tiktok.com: their information, captions and media
files. Use it from Python or from the command line.

### From a Python script

```python
from tiktok_metadata_kit.scraper import TikTokScraper, save_metadata

with TikTokScraper() as scraper:
    video = scraper.get_video("https://www.tiktok.com/@user/video/7470493179767344430")
    print(video.description, video.author.username, video.stats.views)

    scraper.download_media(video, "downloads")  # saves downloads/<id>.mp4

    # Many videos: one result per input; problems don't stop the run.
    save_metadata(scraper.get_videos(links), "videos.csv")
```

### From the command line

The command `tiktok-kit` does the same without writing code. Save
information about videos to a spreadsheet:

```bash
tiktok-kit videos https://www.tiktok.com/@user/video/7470493179767344430 --output videos.csv
```

Download videos from a list of links, with their captions:

```bash
tiktok-kit download --file links.txt --folder downloads --captions
```

### Use it responsibly

The scraper reads public pages as a browser would. Make sure your use
complies with TikTok's terms and with data protection law: videos, captions
and profiles contain personal data. Keep the default pace, and collect only
what your project needs.

**More:** the [scraper guide](https://github.com/Nico-AP/tiktok-metadata-kit/blob/main/docs/scraper.md)
covers batches, errors, pace and retries, media options and export formats;
the [command-line guide](https://github.com/Nico-AP/tiktok-metadata-kit/blob/main/docs/cli.md)
lists all commands and options.

## Research API

Queries TikTok's official Research API with your client key and secret.

```python
from tiktok_metadata_kit.research_api import ResearchAPIClient

with ResearchAPIClient("client_key", "client_secret") as client:
    for video in client.query_videos_by_hashtag(["climate"]):
        print(video["id"], video["username"], video["view_count"])
```

The client follows TikTok's pages, renews its access token and retries
failed requests on its own.

**More:** the [Research API guide](https://github.com/Nico-AP/tiktok-metadata-kit/blob/main/docs/research-api.md)
covers custom queries, fields, resuming long runs, user lookups and errors.

## Citation

If you use this package in your research, please cite it:

> Pfiffner, N. TikTok Metadata Kit [Computer software]. Zenodo.
> https://doi.org/10.5281/zenodo.25388189

```bibtex
@software{pfiffner_tiktok_metadata_kit,
  author    = {Pfiffner, Nico},
  title     = {TikTok Metadata Kit},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25388189},
  url       = {https://doi.org/10.5281/zenodo.25388189}
}
```

This DOI always points to the latest version. To cite the exact version you
used, take its own DOI from the
[Zenodo record](https://doi.org/10.5281/zenodo.25388189). GitHub's "Cite this repository"
button gives the citation in other formats.

## Contributing

Setup, tests and the release process are described in
[CONTRIBUTING.md](https://github.com/Nico-AP/tiktok-metadata-kit/blob/main/CONTRIBUTING.md).

## License

[MIT](https://github.com/Nico-AP/tiktok-metadata-kit/blob/main/LICENSE)
