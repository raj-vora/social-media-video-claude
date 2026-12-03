"""Build the vertical (1080x1920) dividend shorts with ffmpeg: stock footage, on-screen
text from each script section, an animated dividend-per-share chart on the proof
section, and the Parler voiceover.

For each short it renders one clip per body section (sections 2-5) and one per hook
(H1 = section 1 of the voiceover, H2..H5 from hooks/), then joins hook + body, so five
A/B versions cost one body render. Output: videos/<short>_H<i>.mp4 (gitignored previews).

Usage (repo root):
  .venv-tts/bin/python dividend-income-2026/tools/build_short.py [01_coal] [--hooks 1,2,3,4,5] [--force]
Needs the voiceover (generate_voiceovers.py --project dividend-income-2026), the hook
renders (tools/render_hooks.py) and the footage (tools/fetch_footage.py).
"""

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / "src").is_dir()) / "src" / "render"))
# the 9:16 building blocks are shared (src/render/shorts.py); this file keeps only the dividend shorts' own build
from shorts import (BOLD, REG, ACCENT, WHITE, DIM, GREEN, LEAD, run, duration, font, wrap,  # noqa: E402,F401 (re-exported as B.*)
                    chart_frames, line_start, W, H, FPS, GAP, text_png, banner_png, footer_png, norm_clip, render_segment)
from overlays import CTA, OVERLAYS  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
PROJECT = REPO / "dividend-income-2026"
ASSETS = PROJECT / "assets"
OUT = PROJECT / "videos"
WORK = REPO / ".cache" / "dividend_build"

# Footage pool and NSE symbol per short: data/shorts.json
_SHORTS = json.loads((PROJECT / "data" / "shorts.json").read_text(encoding="utf-8"))
POOLS, SYMBOLS = _SHORTS["pools"], _SHORTS["symbols"]


def build(stem, hooks, force):
    short = stem.removesuffix("_short_hindi")
    n = int(short[:2])
    metrics = {r["symbol"]: r for r in json.loads((PROJECT / "data" / "stocks_metrics.json").read_text())}
    row = metrics[SYMBOLS[short]]
    top10 = {r["symbol"]: r for r in csv.DictReader(open(PROJECT / "data" / "top10.csv"))}
    yield_pct = f"{float(top10[SYMBOLS[short]]['screener_yield_pct']) + 1e-6:.1f}"  # 4.25 shows as 4.3
    series = {int(k): v for k, v in row["fy_divs"].items() if 2017 <= int(k) <= 2026}
    first = min(k for k, v in series.items() if v > 0)  # drop pre-listing years, keep real gaps
    series = {k: v for k, v in series.items() if k >= first}
    vo_dir = ASSETS / "voiceover" / "hindi" / stem / "timed"
    timing = json.loads((vo_dir / "timing.json").read_text(encoding="utf-8"))
    pool = POOLS[short]
    work = WORK / short
    work.mkdir(parents=True, exist_ok=True)
    banner, footer = work / "banner.png", work / "footer.png"
    banner_png(n, row["name"], yield_pct, banner)
    footer_png(footer)

    def lines(key):
        """(png, height, start) per on-screen line of segment `key`, synced to the voiceover."""
        items = OVERLAYS[short][key]
        size = 88 if len(items) <= 3 else 64 if len(items) <= 5 else 52
        out = []
        for k, item in enumerate(items):
            sentence, text, keyword = (*item, None)[:3]
            png = work / f"{key}_{k}.png"
            sz = size if len(text) < 26 else int(size * 0.82)
            h = text_png(text, png, sz, GREEN if text == CTA else ACCENT if k == 0 else WHITE)
            out.append((png, h, line_start(timing[key], sentence, keyword)))
        return out

    clips = [norm_clip(c, 16) for c in pool]
    body = []
    for i in (2, 3, 4, 5):  # script sections 2..5
        dest = work / f"body_{i}.mp4"
        if force or not dest.exists():
            clip = clips[-1] if i == 3 else clips[0] if i == 5 else clips[(i - 2) % len(clips)]
            render_segment(dest, clip, vo_dir / f"S{i}.wav", lines(f"S{i}"), banner, footer, series if i == 3 else None, shade=0.42 if i in (3, 4) else 0)
        body.append(dest)
    OUT.mkdir(exist_ok=True)
    for h in hooks:
        key = "S1" if h == 1 else f"H{h}"
        hook_mp4 = work / f"hook_{h}.mp4"
        if force or not hook_mp4.exists():
            render_segment(hook_mp4, clips[(h - 1) % len(clips)], vo_dir / f"{key}.wav", lines(key), banner, footer, None)
        listing = work / f"concat_{h}.txt"
        listing.write_text("".join(f"file '{p}'\n" for p in [hook_mp4, *body]))
        final = OUT / f"{short}_H{h}.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", 0, "-i", listing, "-c", "copy", final])
        print(f"  {final.name}  {duration(final):.1f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("only", nargs="?", default="")
    ap.add_argument("--hooks", default="1,2,3,4,5")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    for path in sorted((PROJECT / "scripts" / "youtube").glob("*_short_hindi.md")):
        if args.only in path.stem:
            print(path.stem)
            build(path.stem, [int(h) for h in args.hooks.split(",")], args.force)


if __name__ == "__main__":
    sys.exit(main())
