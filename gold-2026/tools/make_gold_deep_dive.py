"""Gold deep dives: `make_gold_deep_dive.py STEM audio|video`, e.g. 08_bond_yield_v2_hi.

A thin adapter so src/render/longform_queue.sh (which calls TOOL STEM audio / TOOL STEM video) can voice and render
the gold deep dives. All the work is in dividend-income-2026/tools/make_deep_dive.py (topic mode) with
gold-2026/data/deep_dives/topics.json. Queue example (repo root):
  VOICE_ROOT=gold-2026/assets/voiceover/_queue bash src/render/longform_queue.sh gold-2026/tools/make_gold_deep_dive.py \\
      gold-2026/scripts/shorts 08_bond_yield_hi 08_bond_yield_v2_hi 08_bond_yield_en ...
"""
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
stem, mode = sys.argv[1], sys.argv[2]
m = re.fullmatch(r"(.+?)(?:_(v\d))?_(hi|en|mr|gu)", stem)
code, variant, lang = m.group(1), m.group(2) or "v1", m.group(3)
sys.exit(subprocess.call([str(REPO / ".venv-tts" / "bin" / "python"), str(REPO / "dividend-income-2026" / "tools" / "make_deep_dive.py"),
                          mode, "--lang", lang, "--variant", variant, "--topics", str(REPO / "gold-2026" / "data" / "deep_dives" / "topics.json"),
                          "--topic", code]))
