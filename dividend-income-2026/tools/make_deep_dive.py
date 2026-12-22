"""Dividend deep dives: src/render/deep_dive.py with this series' stocks config.

  make_deep_dive.py audio|video --stock CODE --lang hi|mr|gu [--variant v1|v2|v3]
Every per-stock figure, label, language, footer, variant order and folder is in data/deep_dives/stocks.json.
To add a stock: add its entry there, write scripts/deep_dives/<stock>[_v2|_v3]_<hindi|marathi|gujarati>.md, then run
audio and video (or tools/dd_voice.sh STOCK). No code change.
"""
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "src").is_dir())
STOCKS_JSON = REPO / "dividend-income-2026" / "data" / "deep_dives" / "stocks.json"
sys.path.insert(0, str(REPO / "src" / "render"))
import deep_dive  # noqa: E402

if __name__ == "__main__":
    if "--stocks" not in sys.argv:
        sys.argv[2:2] = ["--stocks", str(STOCKS_JSON)]
    deep_dive.main()
