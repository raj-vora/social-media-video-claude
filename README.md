# social-media-video-claude

[![CI](https://github.com/raj-vora/social-media-video-claude/actions/workflows/ci.yml/badge.svg)](https://github.com/raj-vora/social-media-video-claude/actions/workflows/ci.yml)

A toolchain that turns structured research into short vertical videos. It takes numbers
from market data, writes them into a timed script, narrates the script with neural TTS,
draws animated charts, and renders the timed edit with logos, on-screen text, and end
cards straight to MP4 with ffmpeg. No video editor is needed.

The repository contains the tooling only. The scripts, footage, data tables, and renders
for each series are not included, so the pipeline needs your own content (see
[Running it](#running-it)). The tools are for education. Nothing here is investment advice.

## Pipeline

```mermaid
flowchart LR
    Q[Equibles<br/>company prices, payouts] --> D[Market data<br/>src/marketdata]
    N[NSE<br/>gold ETFs, payout checks] --> D
    Y[Yahoo Finance<br/>InvITs, indices, older history] --> D
    D --> R[Return maths<br/>analyse.py, yearly_returns.py]
    S[Reel script<br/>### timed sections] --> P[script_format.py<br/>parser]
    P --> V[Voiceover<br/>Indic Parler-TTS]
    R --> C[PowerPoint charts<br/>VBA over COM]
    V --> T[Timing and cues<br/>mention_times.py]
    T --> B[Scene builder<br/>build_scene.js writes a scene file]
    C --> B
    B --> E[Logos and end cards<br/>included in the scene]
    E --> F[Render<br/>render_scene.py / ffmpeg to MP4]
    E --> U[Publishing<br/>Instagram and YouTube]
```

## Shared core

Every series runs through the same modules in [`src/`](src/README.md). A series folder holds its scripts, its data
and the JSON the shared tools read, plus thin `make_*.py` wrappers that pass a config path to `src/`.

```mermaid
flowchart LR
    L[config/languages.json<br/>speaker, tempo, footer per language] --> W
    J[series JSON<br/>long-form specs, deep-dive stocks/topics] --> R
    S[scripts<br/>### sections, VO, on-screen text] --> W[voice/take_worker.py<br/>+ parler_worker.py]
    W --> C[(sentence cache)]
    C --> R[render/<br/>longform_spec.py, deep_dive.py, shorts.py, teaser.py]
    P[series plugin<br/>custom panels] --> R
    R --> M[MP4<br/>16:9 long forms, 9:16 shorts]
```

- **One language table.** Hindi, English, Marathi and Gujarati differ only in `src/config/languages.json` (speaker,
  tempo, folder name, text path, footer). No script keeps its own copy.
- **One take worker.** `voice/parler_worker.py` renders missing TTS sentences on the CPU or on a small GPU (text
  encoder on the CPU, decoder in fp16 on the GPU), claiming each with a lock file so several workers can share the
  cache. `voice/take_worker.py` plans the work for any script, short or deep dive.
- **Long forms from JSON.** `render/longform_spec.py` turns a series settings file and one spec per video (chapter
  cards, footage, charts, on-screen text) into a render config for `render/longform_video.py`. A series that needs a
  custom chart adds a small plugin module instead of its own renderer.
- **Shorts and deep dives.** `render/shorts.py` holds the 9:16 building blocks; `render/deep_dive.py` renders
  four-panel deep dives from a stocks or topics JSON.
- **Teasers.** `render/teaser.py` cuts a vertical teaser out of a finished long form: it restacks the text and chart
  areas for 9:16, reuses the original narration and ends on a "full video" card.

## Output paths

- **Scene, then render (default).** `build_scene.js` writes a reel as a scene: a plain
  JSON description of its clips, overlays and voiceover. `render_scene.py` renders it with
  ffmpeg. The format is in [`invit-analysis-2026/render/SCENE.md`](invit-analysis-2026/render/SCENE.md).
- **Dividend, ex-dividend and gold.** These series render directly with ffmpeg through the shared
  `src/render` modules, driven by each series' JSON.
- **CapCut (legacy).** The earlier InvIT builders wrote CapCut projects for hand edits.
  Those scripts are kept for reference; the scene path replaces them.

## Engineering notes

- **Pure logic is separated from side effects.** The script parser
  (`src/voice/script_format.py`) has no TTS dependency, so it is
  tested on its own and reused by the timing and voiceover tools. The return maths
  (`invit-analysis-2026/data/yearly_returns.py`) takes parsed API payloads, so it is tested
  without network access.
- **Expensive work is cached and crash-safe.** Each synthesised sentence is cached under a
  hash of its text and delivery style, so a crash or a restart loses only the sentence in progress. Changing
  the playback tempo re-runs offline, from cache.
- **Output that a human edits is protected.** The draft builders back up a project before
  rewriting it, keep CapCut's draft IDs stable, and skip projects that were edited by hand
  unless forced.
- **Platform identifiers are not stored.** The draft builder generates its device
  fingerprint per machine instead of writing one into the repository.
- **Values live in config, not code.** Speakers, tempos, footers, labels, figures and footage picks are JSON, so a
  new language, stock or video is a data edit. Machine-specific settings come from the environment; see the table
  below.
- **Secrets stay out of the repository.** Credentials are read from a git-ignored
  `.secrets/` folder at run time.

## Repository layout

| Path | Contents |
|---|---|
| `src/` | The shared core: voice (TTS, take worker, timing, script parser), render (long forms, shorts, deep dives, teasers, thumbnails), market data, publishing, config |
| `invit-analysis-2026/` | Explainers on InvITs: return data, charts, voiceover, CapCut drafts, publishing helpers |
| `dividend-income-2026/` | Short and long-form dividend-stock videos: data scripts, footage fetching, overlays, thumbnails |
| `exdiv-nov-2026/` | Ex-dividend shorts and a long-form video: ex-date data, ASR check, thumbnails |
| `gold-2026/` | Gold and Sovereign Gold Bond price analysis and fetching, long-form and deep-dive wrappers |
| `invit-analysis-2026/render/` | Scene format, scene builder and renderer (no CapCut) |
| `tests/` | Unit tests: the script parser and return maths (Python), the timing, overlay and scene helpers (`tests/js`, Node) |
| `pyproject.toml` | `ruff` and `mypy` configuration |
| `.github/workflows/ci.yml` | CI: lint, type check, both test suites, syntax checks |
| `examples/sample_script.md` | One placeholder section showing the script format |

## Quick start

No dependencies are needed to run the tests:

```bash
python -m unittest discover -s tests -v
node --test tests/js/draft_model.test.js
```

The CI workflow runs the lint and type checks (`ruff` and `mypy`, configured in
`pyproject.toml`), the Python tests on Python 3.12, the JavaScript tests with `node:test`,
and a syntax check of every Python and JavaScript file.

## Running it

The full pipeline runs on Windows, because it drives PowerPoint. The scene renderer needs only ffmpeg and Pillow; it was run on Linux.

- **Python 3.12** for the voiceover and image tools. `requirements.txt` lists the packages.
- **Node.js** for the draft builders. They use only the standard library.
- **ffmpeg and ffprobe** on `PATH`.
- **Environment variables.** Set these in your shell or system settings; Node does not read `.env`.

  The CapCut variables are only needed for the legacy CapCut scripts.

  | Variable | Used by | Example |
  |---|---|---|
  | `CAPCUT_DRAFTS_DIR` | draft builders, `render_preview.py` | `%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft` |
  | `CAPCUT_FONT` | `render_preview.py` | path to CapCut's `en.ttf` |
  | `FFPROBE` | probe scripts (optional) | path to `ffprobe` if it is not on `PATH` |
  | `CAPCUT_DEVICE_ID`, `CAPCUT_DISK_ID`, `CAPCUT_MAC_ID` | draft builder (optional) | fixed values for reproducible drafts |
  | `EQUIBLES_API_KEY` | `src/marketdata/equibles.py` (also read from `.env`) | your Equibles key |
  | `PIXABAY_API_KEY` | `fetch_footage.py` (optional) | your Pixabay key |
  | `VIDS_BASE_URL` | `src/publish/host_video.py` (optional) | HTTPS base of your own video host |

- **Publishing credentials** (Meta and YouTube OAuth) go in a git-ignored `.secrets/`
  folder. `src/publish/post_reel.py` describes the files it reads.

The reel-definition file and per-series script modules hold each series' content. They
are not included, so the builders will not run out of the box. Write your own, following
[`examples/sample_script.md`](examples/sample_script.md), to use the pipeline.

## Market data sources

- [Equibles](https://equibles.com): stock market data API
- [Equibles paid plans](https://equibles.com/?ref=MI10) (affiliate link: I earn a commission if you subscribe)

`src/marketdata/` reads three sources and returns them all in the same JSON shape:

- `equibles.py`: listed Indian companies. Each payout is compared with the exchange's own list.
- `nse.py`: gold ETFs and sovereign gold bonds, from NSE's public MCP server. NSE's terms allow informational,
  non-commercial use.
- `marketdata.py`: Yahoo Finance, for InvIT payouts, indices, gold, currencies and older history.

## Status and limitations

- The Python parser and return maths are unit-tested. The pure CapCut helpers (timing,
  segments, text overlays) are unit-tested with `node:test`. The file-writing draft
  builder is checked for syntax only, because it writes into CapCut's project format and
  needs a real CapCut install to verify.
- The scene renderer was checked against the earlier CapCut-based renderer on the same inputs:
  the decoded frames and audio were identical. That check used a stand-in voiceover, because
  the recordings are not in the repository.
- The CapCut project format is undocumented. The builders were reverse-engineered from
  projects saved by CapCut 9.x, and they may break after an upgrade.
- The voiceover and chart steps depend on local hardware and software (a GPU is optional,
  PowerPoint is required for charts).

## License

MIT. See [`LICENSE`](LICENSE).
