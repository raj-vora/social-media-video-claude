# src

Shared code that every series uses. Series folders (`dividend-income-2026/`, `exdiv-nov-2026/`, `gold-2026/`,
`invit-analysis-2026/`) keep only their scripts, data, config JSON and thin entry points. Shared modules never import
from a series folder.

**Rule: values live in config, not code.** Speakers, tempos, footers, labels, figures, footage picks and caption
templates go in `config/*.json` (shared) or the series' `data/**/*.json` (per series). A new stock, language or video
should need a JSON or Markdown edit, not a Python edit. JSON is gitignored by default; config folders are
re-included in `.gitignore`, so add a negation line when you create a new one.

| Path | What it is | Used by |
|---|---|---|
| `config/languages.json` | Per language (hi, en, mr, gu): long name, Parler speaker, tempo, voice text path, long-form footer, spoken "not advice" and "follow" lines. | everything below, through `voice/languages.py` |
| `voice/languages.py` | Reads `languages.json`: `get`, `speaker`, `tempo`, `name`, `code`, `voice_params`, `footer`, `table(**overrides)`. CLI: `languages.py speaker gu`. | all voice and render tools, shell runners |
| `config/defaults.json`, `render/defaults.py` | The footage pool, the 9:16 clip cache, the thumbnail background cache and the English disclaimer line. | `shorts.py`, `thumbnails.py`, `longform_spec.py` |
| `voice/parler_worker.py` | The Parler take loop (CPU fp32 or GPU split fp16), lock files, atomic writes, `--limit` exit 3. `plan_jobs()` + `run()`. | `longform_voice.py`, `take_worker.py` |
| `voice/take_worker.py` | Plans which sentence takes are missing (shorts, deep dives, recap, any script) and runs `parler_worker.py`. Run a CPU and a GPU worker side by side. | every voicing run |
| `voice/longform_voice.py`, `voice/run_longform_voice.sh` | Voice any long-form script with CPU + GPU workers and a watchdog, then assemble section wavs. | all long forms |
| `voice/asr_longform.py` | Whisper check of every take of a long-form script. | all long forms |
| `voice/timing.py` | Sentence-level voicing and timing (`build_text`, `sentences_of`, `FIXED_TAKES`). | every renderer |
| `voice/tts_engines.py`, `voice/script_format.py` | TTS engines + sentence cache; the `### [m:ss–m:ss]` / `**VO:**` script parser. | every voice tool |
| `render/longform_video.py` | The 16:9 long-form renderer (`Series` config, footage, cards, text groups, panels, footer, join, loudness). | all long forms |
| `render/longform_spec.py` | Builds a `Series` from JSON: a series settings file + one spec per video, plus an optional series plugin for custom panels. | gold, dividend top-10 and ex-dividend long forms |
| `render/shorts.py` | 9:16 building blocks: cropped footage clips, on-screen text, banner and footer strips, one rendered segment. | ex-dividend and dividend shorts, deep dives, covers |
| `render/deep_dive.py` | 9:16 deep dives from JSON: a stocks config (fixed panels, reordered per variant) or a topics config (panel specs). | dividend and gold deep dives |
| `render/teaser.py` | 9:16 teasers cut from a finished long form (its own voice, text plate and charts restacked), ending on a "full video" card. JSON spec per teaser; optional burned-in captions need `filmcraft-cli`. | long-form teasers |
| `render/longform_queue.sh` | Voice, Whisper-check and render several long-form stems in a row. | gold long forms |
| `render/common.py` | Fonts (Latin + Devanagari/Gujarati runs), colours, `run`, `duration`, text wrapping, chart frames. | every renderer |
| `render/thumbnails.py` | Thumbnail and cover drawing helpers. | series thumbnail scripts |
| `render/numfmt.py` | Indian digit grouping (`indian(106725)` → `1,06,725`), `trim()`. Standard library only. | captions |
| `marketdata/marketdata.py` | Yahoo Finance chart API: retries on rate limits (429, 5xx), a polite gap between calls, raw-JSON caching. | `nse.py` and the Yahoo-only fetchers |
| `marketdata/equibles.py` | Equibles REST API for listed Indian companies, in Yahoo's JSON shape. Payouts are compared with NSE's (NSE wins for the last 5 years); what it lacks goes to `nse.py`. Needs `EQUIBLES_API_KEY`. | dividend `fetch_dividends.py` |
| `marketdata/nse.py` | NSE's official MCP server, returned in Yahoo's JSON shape: 5 years of closes (split-adjusted here) and payouts. Skips the bond rows NSE returns for PFC, REC, NTPC... before May 2024, and takes older days, demerged stocks and trust payouts from Yahoo, saying so. | `equibles.py`, gold `fetch_prices.py` |
| `publish/` | Posting to Facebook, Instagram and YouTube; accounts in `accounts.json` (see `publish/README.md`). Cron runs these by path. | cron, posting |

## How a series tool finds src

Scripts add `src/voice` and `src/render` to `sys.path` at the top:

```python
REPO = next(p for p in Path(__file__).resolve().parents if (p / "src").is_dir())
sys.path[:0] = [str(REPO / "src" / "voice"), str(REPO / "src" / "render")]
```

## What a series folder keeps

```
<series>/
  scripts/            the video scripts (### [m:ss–m:ss] sections, **VO:** and **On-screen text:** lines)
  data/               figures (CSV), research notes, and the JSON the shared tools read:
    longform/         <series>.json (paths, footage, labels, plugin) + one spec per long form
    deep_dives/       stocks.json or topics.json (+ captions.json)
  tools/              thin wrappers (make_*.py: a path and a call into src/), longform_panels.py (custom panels),
                      and the series' own content modules (exdiv_scripts.py, short_scripts.py)
```

## Still series-specific (by design)
- The dividend-vs-FD recap long form keeps its Python config (per-language keyword tables and comparison images).
- The 10 dividend shorts (`build_short.py`, `make_short.py`, `build_cut.py`) are published and use their own
  A/B hook build on top of `render/shorts.py`.
- `invit-analysis-2026/voiceover/generate_voiceovers.py`, `ab_voice.py`, `mention_times.py`: the InvIT reel and
  A/B pipeline (Windows, CapCut). Nothing shared imports them any more.
