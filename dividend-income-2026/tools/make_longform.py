"""The dividend top-10 long form (scripts/youtube/00_longform_top10_passive_income_hindi.md).

Nothing series-specific is in code here: sections, cards, clips and on-screen text are in
data/longform/00_longform_top10_passive_income.json, series settings in data/longform/dividend.json, and the
custom panels (dividend charts, the ten-yield bars, the rank banner) in tools/longform_panels.py. The renderer is
src/render/longform_video.py, driven by src/render/longform_spec.py.

  .venv-tts/bin/python dividend-income-2026/tools/make_longform.py audio [0 1 2 ...]
  .venv-tts/bin/python dividend-income-2026/tools/make_longform.py video [--only 3] [--force]
Output: dividend-income-2026/videos/longform/00_longform_top10_hindi.mp4; prints YouTube chapters.
"""
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "src").is_dir())
sys.path.insert(0, str(REPO / "src" / "render"))
import longform_spec  # noqa: E402

SERIES = REPO / "dividend-income-2026" / "data" / "longform" / "dividend.json"
STEM = "00_longform_top10_passive_income_hindi"
CFG = longform_spec.build(SERIES, STEM)

if __name__ == "__main__":
    longform_spec.LV.main(CFG)
