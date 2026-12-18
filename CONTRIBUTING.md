# Contributing

How to set up a development environment, run the tests and cut a release.
For how to *use* the package, see the [README](README.md).

Work happens on `dev`: branch from it and open pull requests against it, not
against `main` (see [Branching](#branching)).

## Prerequisites

| Tool          | Version         | Notes                                               |
|---------------|-----------------|-----------------------------------------------------|
| uv            | recent          | Installs Python 3.12 and all dependencies           |
| Git           | any             | Pre-commit hooks are used                           |

Install uv as described in its
[installation guide](https://docs.astral.sh/uv/getting-started/installation/).

## Initial Setup

### 1. Clone the repository

```bash
git clone https://github.com/Nico-AP/tiktok-metadata-kit
cd tiktok-metadata-kit
```

### 2. Install the dependencies

```bash
uv sync
```

This creates `.venv/` with Python 3.12, the package itself (editable) and the
development tools, in exactly the versions pinned in `uv.lock`. Run it again
after pulling changes. Prefix commands with `uv run` to use the environment
without activating it, as below.

### 3. Install the pre-commit hooks

```bash
uv run pre-commit install
uv run pre-commit install --hook-type pre-push
```

The second line adds the `pip-audit` check, which runs on `git push`. The
hooks' own environments are built with uv (through `pre-commit-uv`), so no
separate Python installation is needed.

### Updating dependencies

```bash
uv add "httpx>=0.29"                # a runtime dependency
uv add --dev "pytest>=9.2"          # a development tool
uv lock --upgrade-package ruff      # a newer version within the bounds
```

Commit `pyproject.toml` and `uv.lock` together. When upgrading ruff, also
update its `rev` in `.pre-commit-config.yaml`.

## Testing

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

### How HTTP is mocked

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

### Integration tests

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

#### Setting the env vars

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

## CI and releases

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
