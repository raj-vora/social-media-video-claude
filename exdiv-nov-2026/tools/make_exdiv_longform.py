"""The 5-6 Nov 2026 ex-dividend long form (scripts/00_longform_exdiv_hindi.md).

Nothing series-specific is in code here: sections, cards, clips, panels and on-screen text are in
data/longform/00_longform_exdiv.json, series settings in data/longform/exdiv.json, and the custom panels (payout
table, dividend chart, yield bars) in tools/longform_panels.py. The renderer is src/render/longform_video.py, driven
by src/render/longform_spec.py.

  .venv-tts/bin/python exdiv-nov-2026/tools/make_exdiv_longform.py audio [0 1 2 ...]
  .venv-tts/bin/python exdiv-nov-2026/tools/make_exdiv_longform.py video [--only 3] [--force]
Output: exdiv-nov-2026/videos/00_longform_exdiv_hindi.mp4 (gitignored); prints YouTube chapters.
"""
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "src").is_dir())
sys.path.insert(0, str(REPO / "src" / "render"))
import longform_spec  # noqa: E402

SERIES = REPO / "exdiv-nov-2026" / "data" / "longform" / "exdiv.json"
STEM = "00_longform_exdiv_hindi"
CFG = longform_spec.build(SERIES, STEM)

if __name__ == "__main__":
    longform_spec.LV.main(CFG)
