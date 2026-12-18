# Research API guide

`ResearchAPIClient` is a client for TikTok's official
[Research API](https://developers.tiktok.com/products/research-api). Use it to
find videos by user, hashtag, keyword, region or date, and to look up user
profiles. It needs an approved Research API application; get its
`client_key` and `client_secret` from TikTok's developer portal.

- [Find videos](#find-videos)
- [Write your own query](#write-your-own-query)
- [Choose fields and limit pages](#choose-fields-and-limit-pages)
- [Long runs: save progress and resume](#long-runs-save-progress-and-resume)
- [Look up a user](#look-up-a-user)
- [Retries and errors](#retries-and-errors)

## Find videos

```python
from datetime import date

from tiktok_metadata_kit.research_api import ResearchAPIClient

with ResearchAPIClient("client_key", "client_secret") as client:
    for video in client.query_videos_by_username(["alice", "bob"]):
        print(video["id"], video["username"], video["view_count"])

    for video in client.query_videos_by_hashtag(
        ["climate"],
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 30),
    ):
        print(video["id"], video["video_description"])

    for video in client.query_videos_by_id(["7123456789", "7987654321"]):
        print(video["id"])
```

The methods are generators: they follow TikTok's pages on their own and yield
one video at a time, as a dictionary with TikTok's field names. Use the client
inside a `with` block, or call `client.close()` when done.

**Dates.** Without dates, a query covers the last 30 days. TikTok accepts at
most 30 days per query; for a longer period, run one query per month.

## Write your own query

`query_videos` takes a query in TikTok's own format: conditions under `and`,
`or` and `not`, each with a `field_name`, an `operation` and `field_values`:

```python
query = {
    "and": [
        {"operation": "IN", "field_name": "region_code", "field_values": ["DE", "AT", "CH"]},
        {"operation": "EQ", "field_name": "keyword", "field_values": ["election"]},
    ],
    "not": [
        {"operation": "EQ", "field_name": "video_length", "field_values": ["SHORT"]},
    ],
}

with ResearchAPIClient("client_key", "client_secret") as client:
    for video in client.query_videos(query, start_date=date(2026, 11, 1)):
        print(video["id"])
```

TikTok's [query documentation](https://developers.tiktok.com/doc/research-api-specs-query-videos)
lists the fields and operations. The [field reference](fields.md) lists the
fields the client gets and compares them with the scraper.

## Choose fields and limit pages

`QueryVideosOptions` sets which fields to get and how many pages to fetch:

```python
from tiktok_metadata_kit.research_api import QueryVideosOptions

opts = QueryVideosOptions(
    fields=["id", "view_count"],  # default: all fields the client knows
    max_count=50,                 # videos per page, 1–100 (default 100)
    max_pages=10,                 # stop after 10 pages (default: all)
)

with ResearchAPIClient("client_key", "client_secret") as client:
    for video in client.query_videos_by_username(["alice"], options=opts):
        print(video["id"], video["view_count"])
```

`is_random=True` returns videos in random order instead of newest first.

## Long runs: save progress and resume

`query_videos_pages` yields TikTok's pages instead of single videos. Each page
has a `cursor` and a `search_id`; save them to continue an interrupted run
later:

```python
with ResearchAPIClient("client_key", "client_secret") as client:
    for page in client.query_videos_pages(query):
        data = page["data"]
        for video in data["videos"]:
            print(video["id"])
        save_progress(data.get("cursor"), data.get("search_id"))  # your own function
```

To resume, pass both back:

```python
opts = QueryVideosOptions(cursor=saved_cursor, search_id=saved_search_id)

with ResearchAPIClient("client_key", "client_secret") as client:
    for page in client.query_videos_pages(query, options=opts):
        ...
```

## Look up a user

`query_user_info` returns TikTok's response for one user: no pages, a single
dictionary.

```python
with ResearchAPIClient("client_key", "client_secret") as client:
    info = client.query_user_info("alice")
    print(info["data"]["follower_count"], info["data"]["video_count"])
```

## Retries and errors

The client gets an access token when it is created and renews it before it
expires. Requests that fail because of network trouble, rate limits (429) or
server errors (5xx) are tried again up to five times, with growing waits; a
`Retry-After` header from TikTok is honored (up to five minutes).

If a request still fails, the client raises one of these errors:

| Error                                  | Meaning                                              |
|----------------------------------------|------------------------------------------------------|
| `ResearchAPIAccessTokenRetrievalError` | No access token: check the client key and secret     |
| `ResearchAPIError`                     | Base class of the errors below; any other API error  |
| `ResearchAPIInvalidParamsError`        | TikTok rejected the query (400)                      |
| `ResearchAPIAccessTokenInvalidError`   | The access token was refused (401)                   |
| `ResearchAPIRateLimitExceededError`    | Rate limit or daily quota exceeded (429)             |
| `ResearchAPIInternalServerError`       | An error on TikTok's side (500)                      |

`ResearchAPIAccessTokenRetrievalError` is not a `ResearchAPIError`; catch it
separately.
