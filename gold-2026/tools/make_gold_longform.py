"""Render any gold-series long form in any of its languages: LF-02 SGB (Hindi), LF-04 "gold down 30%",
LF-05 "SGB or ETF".

Nothing gold-specific is in code. The renderer is src/render/longform_video.py, driven by src/render/longform_spec.py
from JSON: gold-2026/data/longform/gold.json (series settings and the chart labels per language) and one spec per
video in the same folder (footage, chapter card and chart per section). On-screen text comes from each script's
**On-screen text:** lines, so a script edit needs no change here. Speaker, tempo and footer per language:
src/config/languages.json.

Steps (repo root), e.g. for the Hindi LF-04:
  1. Voice:  bash src/voice/run_longform_voice.sh gold-2026/scripts/longform_04_gold_dip_hi.md "" hi "" hi
             .venv-tts/bin/python src/voice/asr_longform.py --script gold-2026/scripts/longform_04_gold_dip_hi.md --lang hi --text-lang hi
  2. Audio:  .venv-tts/bin/python gold-2026/tools/make_gold_longform.py longform_04_gold_dip_hi audio
  3. Video:  .venv-tts/bin/python gold-2026/tools/make_gold_longform.py longform_04_gold_dip_hi video [--only 3] [--force]
Or all three steps for several stems: bash src/render/longform_queue.sh gold-2026/tools/make_gold_longform.py gold-2026/scripts STEM...
Output: gold-2026/videos/<script stem>.mp4 (gitignored).
To add a video: write its scripts, add gold-2026/data/longform/<stem without language>.json, add any new chart labels
to gold.json.
"""
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "src").is_dir())
sys.path.insert(0, str(REPO / "src" / "render"))
import longform_spec  # noqa: E402

SERIES = REPO / "gold-2026" / "data" / "longform" / "gold.json"


def build(stem):
    return longform_spec.build(SERIES, stem)


if __name__ == "__main__":
    longform_spec.main(SERIES)
