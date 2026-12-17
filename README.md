# TikTok Metadata Kit

[![PyPI version](https://img.shields.io/pypi/v/tiktok-metadata-kit.svg)](https://pypi.org/project/tiktok-metadata-kit/)
[![Python versions](https://img.shields.io/pypi/pyversions/tiktok-metadata-kit.svg)](https://pypi.org/project/tiktok-metadata-kit/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Nico-AP/tiktok-metadata-kit/blob/main/LICENSE)
[![Tests](https://github.com/Nico-AP/tiktok-metadata-kit/actions/workflows/test.yml/badge.svg)](https://github.com/Nico-AP/tiktok-metadata-kit/actions/workflows/test.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

A Python library for TikTok metadata collection, with support for web scraping and the TikTok Research API.

## Quickstart

### Install

The install includes the Research API client, the scraper and the
command-line tool `tiktok-kit`:

```bash
pip install tiktok-metadata-kit
```

### Use the Research API client

Get your `client_key` and `client_secret` from the [TikTok Research API portal](https://developers.tiktok.com/products/research-api).

```python
from tiktok_metadata_kit.research_api import (
    ResearchAPIClient,
    QueryVideosOptions,
)

# Stream videos for a set of users — cursor-based pagination handled for you.
with ResearchAPIClient("client_key", "client_secret") as client:
    for video in client.query_videos_by_username(["alice", "bob"]):
        print(video["id"], video["username"])

# Stream videos by ID with a smaller field set and a safety cap on pages.
opts = QueryVideosOptions(
    fields=["id", "view_count"],
    max_count=50,
    max_pages=10,
)
for video in client.query_videos_by_id(["7123456789", "7987654321"], options=opts):
    print(video["id"], video["view_count"])

# Page-level iteration.
for page in client.query_videos_pages({"and": [...]}):

    cursor=page["data"].get("cursor"),
    search_id=page["data"].get("search_id"),

    for video in page["data"]["videos"]:
        print(video["id"])

# Single-shot user metadata lookup (no pagination).
info = client.query_user_info("alice")
print(info["data"]["follower_count"])
```

The client handles token retrieval and proactive refresh, retries transient
failures (429, 5xx, network errors) with exponential backoff, and honors
`Retry-After`. See the docstrings on
[`ResearchAPIClient`](src/tiktok_metadata_kit/research_api/client.py) for the
full API surface, including raw queries and resume-from-checkpoint via
`QueryVideosOptions(cursor=..., search_id=...)`.

### Use the scraper

The scraper reads public videos from tiktok.com, without an account or API
access: their information, their caption (transcript) and their media files.

**Use it responsibly.** The scraper reads public pages as a browser would.
Make sure your use complies with TikTok's terms and with data protection
law: videos, captions and profiles contain personal data. Keep the default
pace, and collect only what your project needs.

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

Everything TikTok sent about the video is kept in `video.raw`, for fields
that have no attribute of their own. `video.scraped_at` says when the page
was loaded, i.e. when the `stats` were taken, and `video.to_dict()` gives
all fields as a dictionary ready to save as JSON.

**Many videos.** `get_videos` handles a list and doesn't stop on a single
problem. Each result says whether it worked:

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

**Errors.** `get_video` raises an error instead. All of them can be caught
with `ScraperError`. A `StoppedError` means the scraper gave up on the whole
run, not on one video; its cause is the last request's error:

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

**Pace.** The scraper waits about one second between videos (±30%, so
requests are not perfectly regular). Change it with
`TikTokScraper(delay=2.0)`. Requesting many videos quickly makes TikTok
refuse requests sooner.

**Retries and pauses.** A request that fails because of network trouble or a
server error is tried again twice, after 2 and 4 seconds. When TikTok refuses
to serve the scraper, it gets fresh cookies and pauses before trying again:
1 minute, then 2, then 4. If TikTok still refuses, it gives up with
`TooManyBlocksError`. Pauses are reported through Python's `logging`. To change
these rules, pass a `RetryPolicy`:

```python
from tiktok_metadata_kit.scraper import RetryPolicy, TikTokScraper

scraper = TikTokScraper(retry=RetryPolicy(cooldown=120, max_cooldowns=5))
```

`RetryPolicy(max_cooldowns=0)` turns pausing off: the first refusal raises
`BlockedError`, for programs that pause on their own.

**Media.** Videos are saved without TikTok's watermark by default; pass
`watermark=True` for TikTok's own download file. `scraper.list_media(video)`
lists every file TikTok offers (qualities, codecs), and
`download_media(video, folder, source=...)` saves a specific one. Download
soon after getting the video: the links expire, and they only work with the
scraper that loaded the video.

With `metadata=True`, `download_media` also saves the video's information as
`<id>.json` next to its media (inside the folder for a slideshow): all
fields, TikTok's complete data and which file came from where. The files
then stay self-explanatory wherever they are copied.

**Save the information to a file.** The function `save_metadata` writes the
information about videos, or about the results of `get_videos`, to a file.
It saves no media files; `download_media` does that. The file's name decides
the format:

```python
from tiktok_metadata_kit.scraper import TikTokScraper, save_metadata

with TikTokScraper() as scraper:
    save_metadata(scraper.get_videos(links), "videos.jsonl")
```

| Ending      | Format                                                                 |
|-------------|------------------------------------------------------------------------|
| `.csv`      | A spreadsheet: one row per video with the most useful fields           |
| `.jsonl`    | JSON Lines: one line per video, including TikTok's complete data       |
| `.jsonl.gz` | The same, compressed; recommended for many videos                      |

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

### Use the command-line tool

Installing the package adds the command `tiktok-kit`.

Save information about videos to a spreadsheet (`.csv`) or, with all raw
data, to JSON Lines (`.jsonl`, or compressed `.jsonl.gz`):

```bash
tiktok-kit videos https://www.tiktok.com/@user/video/7470493179767344430 --output videos.csv
```

Download videos and slideshows, with their captions and an `<id>.json` file
with each video's information:

```bash
tiktok-kit download --file links.txt --folder downloads --captions --metadata
```

`--file` takes a text file with one ID or link per line, or a CSV file with a
column of links. `tiktok-kit download` also writes `report.csv` to the folder,
listing what was saved for each video. The tool pauses when TikTok refuses
it, and stops if TikTok keeps refusing or five videos in a row fail; run it
again later with the remaining videos.
`tiktok-kit --help` lists all options.


## Development

### Prerequisites

| Tool          | Version         | Notes                                               |
|---------------|-----------------|-----------------------------------------------------|
| uv            | recent          | Installs Python 3.12 and all dependencies           |
| Git           | any             | Pre-commit hooks are used                           |

Install uv as described in its
[installation guide](https://docs.astral.sh/uv/getting-started/installation/).
You don't need to install Python yourself: uv downloads the version given in
`.python-version` if it's missing.

### Initial Setup

#### 1. Clone the repository

```bash
git clone https://github.com/Nico-AP/tiktok-metadata-kit
cd tiktok-metadata-kit
```

#### 2. Install the dependencies

```bash
uv sync
```

This creates `.venv/` with Python 3.12, the package itself (editable) and the
development tools, in exactly the versions pinned in `uv.lock`. Run it again
after pulling changes. Prefix commands with `uv run` to use the environment
without activating it, as below.

#### 3. Install the pre-commit hooks

```bash
uv run pre-commit install
uv run pre-commit install --hook-type pre-push
```

The second line adds the `pip-audit` check, which runs on `git push`. The
hooks' own environments are built with uv (through `pre-commit-uv`), so no
separate Python installation is needed.

#### Updating dependencies

```bash
uv add "httpx>=0.29"                # a runtime dependency
uv add --dev "pytest>=9.2"          # a development tool
uv lock --upgrade-package ruff      # a newer version within the bounds
```

Commit `pyproject.toml` and `uv.lock` together. When upgrading ruff, also
update its `rev` in `.pre-commit-config.yaml`.

### Testing

Tests live at the project root in `tests/`, mirroring the package layout
(e.g. `tests/research_api/` covers `src/tiktok_metadata_kit/research_api/`).
They are not packaged into the distribution.

Run the full suite:

```bash
uv run pytest
```

Run a single subpackage or file:

```bash
uv run pytest tests/research_api/
uv run pytest tests/research_api/test_retry.py -v
```

Coverage:

```bash
uv run coverage run -m pytest
uv run coverage report
```

#### How HTTP is mocked

The Research API client takes a `transport=` constructor argument so tests
can inject an `httpx.MockTransport` and drive the client without network
access or real credentials. The `MockHandler` helper in
`tests/research_api/conftest.py` records each request and returns programmed
responses in FIFO order — see existing tests for usage patterns.

The scraper tests use the same mechanism: `TikTokScraper(transport=...)`
takes an `httpx.MockTransport`, and `FakeTikTok` in
`tests/scraper/conftest.py` serves fake pages and files per URL. Nothing
contacts tiktok.com.

No live API credentials are needed to run the suite.

#### Integration tests

Integration tests live in `tests/integration/` and hit the real TikTok
Research API. They are marked with `@pytest.mark.integration` and
**excluded from the default `pytest` run** so day-to-day development stays
fast and credential-free.

Run them explicitly:

```bash
uv run pytest -m integration
```

They will skip (not fail) unless these env vars are set:

| Variable                       | Purpose                                  |
|--------------------------------|------------------------------------------|
| `TIKTOK_RESEARCH_API_KEY`      | Client key for the Research API.         |
| `TIKTOK_RESEARCH_API_SECRET`   | Client secret for the Research API.      |

##### Setting the env vars

**Inline, for a single invocation** (bash / zsh):

```bash
TIKTOK_RESEARCH_API_KEY=your-key \
TIKTOK_RESEARCH_API_SECRET=your-secret \
uv run pytest -m integration
```

**Inline, for a single invocation** (Windows PowerShell):

```powershell
$env:TIKTOK_RESEARCH_API_KEY = "your-key"
$env:TIKTOK_RESEARCH_API_SECRET = "your-secret"
uv run pytest -m integration
```

**Persistent for the current shell session** (bash / zsh):

```bash
export TIKTOK_RESEARCH_API_KEY=your-key
export TIKTOK_RESEARCH_API_SECRET=your-secret
```

**Persistent for the user** (Windows, PowerShell):

```powershell
[Environment]::SetEnvironmentVariable("TIKTOK_RESEARCH_API_KEY", "your-key", "User")
[Environment]::SetEnvironmentVariable("TIKTOK_RESEARCH_API_SECRET", "your-secret", "User")
```

Restart the shell after running these so the new values are picked up.

**From a `.env` file** — keep credentials out of shell history and out of the
repo. Create a project-local `.env` (already covered by `.gitignore`):

```
TIKTOK_RESEARCH_API_KEY=your-key
TIKTOK_RESEARCH_API_SECRET=your-secret
```

Let uv load it for the run:

```bash
uv run --env-file .env pytest -m integration
```

Or load it into the shell before running pytest:

```bash
set -a; source .env; set +a    # bash / zsh
```

```powershell
Get-Content .env | ForEach-Object {
    if ($_ -match '^\s*([^#=]+)=(.*)$') { $env:($matches[1].Trim()) = $matches[2].Trim() }
}
```

Note that integration tests consume API quota — keep them minimal and
favor `max_count=1` style probes for shape assertions.

## CI / Release

### Branching

| Branch  | Purpose                                                                                                           |
|---------|-------------------------------------------------------------------------------------------------------------------|
| `main`  | Stable. Only ever advances when cutting a release. Each commit on `main` corresponds to a tagged version on PyPI. |
| `dev`   | Integration branch. Day-to-day work lands here via feature-branch PRs.                                            |

Feature branches → PR → squash merge to `dev`. When ready to release: PR `dev` →
`main` as a regular merge (no squash), so `dev` and `main` stay in step; tag the
merge commit, release. `git log --first-parent main` lists one commit per release.

### Workflows

Three GitHub Actions workflows live in `.github/workflows/`:

| Workflow                      | Trigger                              | What it does                                                                                                |
|-------------------------------|--------------------------------------|-------------------------------------------------------------------------------------------------------------|
| `test.yml`                    | push to `main`/`dev`; all PRs        | Runs `ruff check` and `pytest` with coverage (80% gate).                                                    |
| `release-testpypi.yml`        | push of a tag matching `v*`          | Runs tests, builds sdist + wheel (version derived from the tag via `hatch-vcs`), publishes to **TestPyPI**. |
| `publish-pypi.yml`            | a GitHub Release is published        | Same checks and build, publishes to **production PyPI**.                                                    |

Both release workflows use **trusted publishing** (OIDC) — no PyPI API tokens
are stored as GitHub Secrets.

### Versioning

The package version is derived from git tags by
[`hatch-vcs`](https://github.com/ofek/hatch-vcs) — there is **no `version`
field in `pyproject.toml`** to maintain. The `v*` tag *is* the version:

| Git state                          | Built version            |
|------------------------------------|--------------------------|
| `HEAD` is exactly on tag `v1.2.0`  | `1.2.0`                  |
| `v1.2.0rc1`                        | `1.2.0rc1` (prerelease)  |
| 3 commits past `v1.2.0`            | `1.2.1.dev3+g<sha>`      |
| 3 commits past + dirty tree        | `1.2.1.dev3+g<sha>.d...` |

The `+g<sha>` suffix is a PEP 440 local version identifier — valid in
metadata, ignored by PyPI publishing (you can't upload `+local` versions),
and lets editable installs report a distinguishable dev version.

`tiktok_metadata_kit.__version__` reads this resolved version via
`importlib.metadata` at import time, so it always reflects the installed
wheel/sdist.

### Cutting a release

The two-step flow lets you smoke-test the wheel on TestPyPI before promoting
it to production PyPI.

1. **Merge `dev` → `main`** via PR.
2. **Tag the release commit on `main`** and push the tag:

   ```bash
   git tag v1.2.0rc1   # or v1.2.0 for a final release
   git push --tags
   ```

   This fires `release-testpypi.yml`, which uploads to TestPyPI. The tag
   becomes the version — no `pyproject.toml` bump required.

3. **Smoke-test the TestPyPI wheel:**

   ```bash
   pip install -i https://test.pypi.org/simple/ \
       --extra-index-url https://pypi.org/simple/ \
       --pre tiktok-metadata-kit==1.2.0rc1
   python -c "from tiktok_metadata_kit.research_api import ResearchAPIClient"
   python -c "from tiktok_metadata_kit.scraper import TikTokScraper"
   tiktok-kit --version
   ```

   (The `--extra-index-url` lets pip resolve regular dependencies from real
   PyPI; otherwise it only sees TestPyPI's smaller index.)

4. **Create a GitHub Release** on the tag (GitHub UI → Releases → "Draft a new release"
   → pick the tag → check "Set as a pre-release" for `aN`/`bN`/`rcN` versions).
   Publishing the Release fires `publish-pypi.yml`, which uploads to PyPI.

For a final (non-prerelease) release, repeat with a clean version
(`v1.2.0`) and leave the "pre-release" checkbox unchecked.

### Prereleases

PyPI accepts prerelease versions and `pip` ignores them by default. Users
who want them opt in with `--pre`:

```bash
pip install tiktok-metadata-kit --pre
```

Tag naming follows PEP 440: `v1.2.0a1` (alpha), `v1.2.0b1` (beta),
`v1.2.0rc1` (release candidate).
