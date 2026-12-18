# What information you get

This page lists the information this package gets about videos and
accounts, side by side for the [scraper](scraper.md) and the
[Research API client](research-api.md).

- **Scraper**: the attribute of a `Video`. JSON Lines files from
  `save_metadata` and `tiktok-kit videos` use the same names; CSV files use
  flat column names such as `author_username` or `views`, and leave out
  `music.id`.
  TikTok doesn't document its pages, so the meanings given here are based on
  what the pages contain.
- **Research API**: the field name in the dictionaries the client returns.
  TikTok's official documentation describes each field and its format: see
  [video fields](https://developers.tiktok.com/doc/research-api-specs-query-videos)
  and [user fields](https://developers.tiktok.com/doc/research-api-specs-query-user-info).

A dash means this package doesn't get that information through that route.

- [Videos](#videos)
- [Engagement figures](#engagement-figures)
- [Accounts](#accounts)
- [Transcripts and media files](#transcripts-and-media-files)
- [Beyond this list](#beyond-this-list)

## Videos

| Information                 | Scraper                                        | Research API                     | Notes                                                                                                 |
|-----------------------------|------------------------------------------------|----------------------------------|-------------------------------------------------------------------------------------------------------|
| Video ID                    | `id`                                           | `id`                             |                                                                                                       |
| Link                        | `url`                                          | —                                |                                                                                                       |
| Description                 | `description`                                  | `video_description`              |                                                                                                       |
| Posting time                | `created_at`                                   | `create_time`                    | Scraper: a `datetime` in UTC. Research API: a Unix timestamp                                          |
| Length in seconds           | `duration`                                     | `video_duration`                 |                                                                                                       |
| Hashtags                    | `hashtags`                                     | `hashtag_names`                  | The Research API also has `hashtag_info_list` with more details                                       |
| Country                     | `location`                                     | `region_code`                    | A country code, e.g. `"DE"`                                                                           |
| Language of the description | `language`                                     | —                                | As detected by TikTok                                                                                 |
| Sound                       | `music.id`                                     | `music_id`                       |                                                                                                       |
| Sound's title and maker     | `music.title`, `music.author`                  | —                                |                                                                                                       |
| Sound made for this video   | `music.is_original`                            | —                                |                                                                                                       |
| Photo post (slideshow)      | `is_slideshow`                                 | —                                |                                                                                                       |
| Ad                          | `is_ad`                                        | —                                |                                                                                                       |
| Labelled as AI-generated    | `is_ai_generated`                              | —                                |                                                                                                       |
| Content category            | `diversification_id`, `diversification_labels` | —                                | E.g. `["Movies & TV works", "Entertainment Culture", "Entertainment"]`                                |
| Playlist                    | —                                              | `playlist_id`                    |                                                                                                       |
| Mentioned accounts          | —                                              | `video_mention_list`             |                                                                                                       |
| Effects                     | —                                              | `effect_ids`, `effect_info_list` |                                                                                                       |
| Stickers                    | —                                              | `sticker_info_list`              |                                                                                                       |
| Verified as STEM content    | —                                              | `is_stem_verified`               |                                                                                                       |
| TikTok's labels and tags    | —                                              | `video_label`, `video_tag`       | See TikTok's [field documentation](https://developers.tiktok.com/doc/research-api-specs-query-videos) |
| When the data was collected | `scraped_at`                                   | —                                | Record the time of your query yourself                                                                |

## Engagement figures

| Information | Scraper          | Research API      |
|-------------|------------------|-------------------|
| Views       | `stats.views`    | `view_count`      |
| Likes       | `stats.likes`    | `like_count`      |
| Comments    | `stats.comments` | `comment_count`   |
| Shares      | `stats.shares`   | `share_count`     |
| Saves       | `stats.saves`    | `favorites_count` |
| Reposts     | `stats.reposts`  | —                 |

**The scraper's figures are rounded.** TikTok's page gives large figures the
way it displays them, e.g. 47,800,000 instead of the exact count; only
`saves` is always exact. The Research API gives exact counts. If exact
figures matter for your analysis, prefer the Research API.

Both routes give the figures at the moment of collection.

## Accounts

The scraper gets the account that posted each video. The Research API client
looks up any account by name with `query_user_info`; its videos contain only
the `username`.

| Information          | Scraper (`video.author`) | Research API (`query_user_info`)    | In Research API videos |
|----------------------|--------------------------|-------------------------------------|------------------------|
| Account ID           | `id`                     | —                                   | —                      |
| Username             | `username`               | (the name you look up)              | `username`             |
| Display name         | `nickname`               | `display_name`                      | —                      |
| Verified             | `verified`               | `is_verified`                       | —                      |
| Bio and its link     | —                        | `bio_description`, `bio_url`        | —                      |
| Profile picture      | —                        | `avatar_url`                        | —                      |
| Followers, following | —                        | `follower_count`, `following_count` | —                      |
| Total likes          | —                        | `likes_count`                       | —                      |
| Number of videos     | —                        | `video_count`                       | —                      |

## Transcripts and media files

| Information                | Scraper                                 | Research API    |
|----------------------------|-----------------------------------------|-----------------|
| Transcript                 | `scraper.get_caption(video)`            | `voice_to_text` |
| Video file                 | `scraper.download_media(video, folder)` | —               |
| Slideshow images and music | `scraper.download_media(video, folder)` | —               |

The scraper's transcript is a `Caption` with `text`, the WebVTT file with
timings (`vtt`), its `language` and `is_auto_generated`. It exists only if
`video.has_caption` is true. The Research API's `voice_to_text` is plain
text.

## Beyond this list

- **Scraper.** `video.raw` keeps everything TikTok's page sent about the
  video, including fields with no attribute of their own. Its contents are
  not documented and can change.
- **Research API.** The client gets every video field listed above by
  default; pass `QueryVideosOptions(fields=[...])` to get fewer. It supports
  two of the Research API's endpoints: video search and user info. Other
  endpoints TikTok offers, such as comments or followers, are not supported
  yet.
