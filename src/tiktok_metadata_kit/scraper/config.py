"""Fixed values used by the scraper."""

MAIN_URL = "https://www.tiktok.com/"
VIDEO_URL = "https://www.tiktok.com/@tiktok/video/{id}"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "DNT": "1",
    "Upgrade-Insecure-Requests": "1",
}

# Pacing of page requests: on average DEFAULT_DELAY seconds between the starts
# of two requests, varied randomly by DEFAULT_JITTER fraction (0.3 = +/-30%).
DEFAULT_DELAY = 1.0
DEFAULT_JITTER = 0.3

# Seconds to wait for TikTok to accept a connection (CONNECT_TIMEOUT),
# and for data to arrive (READ_TIMEOUT).
CONNECT_TIMEOUT = 5.0
READ_TIMEOUT = 30.0

# HTTP statuses TikTok answers with when it refuses to serve the scraper.
BLOCKED_STATUS_CODES = frozenset({403, 429})

# Bytes read at a time while downloading a file.
DOWNLOAD_CHUNK_SIZE = 64 * 1024
