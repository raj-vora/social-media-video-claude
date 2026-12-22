# Publishing

Posts reels (Instagram, Facebook Page, YouTube Shorts) for any series. Nothing here is specific to one series:
what to post comes from `previews_shorts/captions.json`, keyed by reel (`KEY.video`, `KEY.instagram.caption`,
`KEY.facebook.caption`, `KEY.youtube.title|description`).

## Accounts: `accounts.json`
Each account has its secrets folder (`.secrets` by default), an optional Facebook Page id, and its default title,
caption and tags. `config.py` loads the account named by `PUBLISH_ACCOUNT`, else the `default` entry.
Other settings: `PUBLISH_SHORTS` (the reel folder, default `previews_shorts`) and `PUBLISH_SECRETS` (overrides the
account's secrets folder). `python3 config.py show` prints the active account; `python3 config.py get shorts` prints one path.

Secrets (never printed): `meta.json` (Facebook/Instagram token and ids), `youtube_client_secret.json`,
`youtube_token.json`.

## Scripts
| Script | What it does |
|---|---|
| `scheduled_post.sh KEY [--dry-run]` | Cron wrapper. Posts one reel to Facebook, YouTube and Instagram, each with its own status and marker. Removes its own cron line (`# post:KEY`) when done. |
| `fb_series_post.sh KEY [--dry-run]` | Facebook Page only, for re-running a series on the Page. Removes its own cron line (`# fbseries:KEY`). |
| `post_fb_reel.py VIDEO --caption TEXT [--cover JPG] [--dry-run]` | Facebook Page reel upload. |
| `post_reel.py VIDEO [--only instagram|youtube] [--title] [--caption] [--dry-run]` | Instagram trial reel and YouTube Short. Title, caption and tags default to the account's. |
| `yt_schedule.py KEY ... [--dry-run]` | Uploads a reel to YouTube as private with `publishAt` = its cron slot. |
| `upload_longform.py VIDEO ... [--publish-at UTC]` | Uploads a 16:9 long form to YouTube with its title, description and thumbnail, now or scheduled. |
| `ig_find.py SINCE CAPTION_FILE` | Checks the Instagram feed for a reel after a failed attempt, so `scheduled_post.sh` never posts it twice. |
| `host_video.py FILE` | Puts a file on the public video server and prints its URL (`VIDS_BASE_URL` in `.env`). |
| `serve_videos.py` | The public video server (`@reboot` cron). |

Dry runs (`--dry-run`) check credentials and reachability and do not post or change the cron file.

## Cron tags
`# post:KEY` (full posting), `# fbseries:KEY` (Facebook series). The wrappers match these tags to remove their own
line, so keep the tag at the end of the line.

## Still series-specific
- `scheduled_post.sh` calls `exdiv-nov-2026/tools/make_covers.py` to make a cover when a reel has none. Move that
  cover step into the series that owns the cover maker before adding another series that needs covers.
- Captions and reel keys are data (`captions.json`), not code.
