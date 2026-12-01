"""Build the 16:9 long-form video (scripts/youtube/00_longform_top10_passive_income_hindi.md).

This file holds only the dividend top-10 series' data and panels. The renderer is longform_video.py (shared).

  audio   voice every section with the same Parler voice as the shorts (sentence takes are cached),
          write assets/voiceover/hindi/longform/L<k>.wav and L<k>.json (sentence times)
  video   render each section (footage, banner, chapter card, synced text, animated chart), join them,
          and apply one loudness pass; prints YouTube chapter times

Usage (repo root):
  .venv-tts/bin/python dividend-income-2026/tools/make_longform.py audio 0 1 2     # CPU Parler: ~3 sections per process
  .venv-tts/bin/python dividend-income-2026/tools/make_longform.py video [--only 3] [--force]
Output: videos/longform/00_longform_top10_hindi.mp4
"""

import pathlib as _pl, sys as _sys
_REPO = next(p for p in _pl.Path(__file__).resolve().parents if (p / "src").is_dir())
_sys.path[:0] = [str(_REPO / "src" / "voice"), str(_REPO / "src" / "render")]  # shared modules, see src/README.md
import csv
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_short as B  # noqa: E402
import longform_video as LV  # noqa: E402
from longform_data import SECTIONS  # noqa: E402
import languages as LG  # noqa: E402

PROJECT, ASSETS = B.PROJECT, B.ASSETS
W, H, FPS, GAP = LV.W, LV.H, LV.FPS, LV.GAP
CHART_AT = 2.4  # seconds into a chapter before the chart appears (the chapter card is up first)
FOOTER = "Not investment advice | Pre-tax | Past is not future"

CFG = LV.Series(
    name="dividend_top10",
    script=PROJECT / "scripts" / "youtube" / "00_longform_top10_passive_income_hindi.md",
    sections=SECTIONS,
    lang_dir=ASSETS / "voiceover" / "hindi" / "longform",
    work=B.WORK / "longform",
    out_dir=B.OUT / "longform",
    final_name="00_longform_top10_hindi.mp4",
    voice_params=LG.voice_params("hi"),
    tempo=1.1,
    footage=ASSETS / "videos",
    dim=0.22,
    text_after_card=False,
    footer=FOOTER,
    panel_for=None,  # set below
    overlays_for=None,  # set below
)


# ------------------------------------------------------------------ series panels and overlays
def banner_wide(rank, name, yld, dest):
    img = Image.new("RGBA", (900, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, 900, 120), 36, fill=(0, 0, 0, 175))
    d.text((40, 60), f"#{rank}", font=B.font(70), fill=B.ACCENT, anchor="lm")
    x0 = 40 + d.textlength(f"#{rank}", font=B.font(70)) + 28
    chip = f"{yld}% YIELD"
    d.text((870, 60), chip, font=B.font(38), fill=B.GREEN, anchor="rm")
    size, room = 52, 870 - d.textlength(chip, font=B.font(38)) - x0 - 24
    while d.textlength(name.upper(), font=B.font(size)) > room:
        size -= 2
    d.text((x0, 60), name.upper(), font=B.font(size), fill=B.WHITE, anchor="lm")
    img.save(dest)


def yield_frames(rows, stdin, seconds):
    """Horizontal bars of the ten yields, growing in."""
    cw, ch = PANEL_SIZE_W, PANEL_SIZE_H
    top = max(v for _, v in rows) * 1.12
    for f in range(int(seconds * FPS)):
        grow = 1 - (1 - min(1.0, f / (FPS * 2.0))) ** 3
        img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, cw, ch), 36, fill=(8, 12, 22, 205))
        d.text((40, 22), "Dividend yield today, top 10 (%)", font=B.font(34), fill=B.WHITE)
        for i, (name, v) in enumerate(rows):
            y = 90 + i * 53
            d.text((40, y + 20), name, font=B.font(27, False), fill=B.DIM, anchor="lm")
            wbar = (cw - 330) * v / top * grow
            d.rounded_rectangle((250, y + 4, 250 + max(6, wbar), y + 38), 8, fill=B.ACCENT if i == 0 else (90, 160, 255))
            if grow > 0.9:
                d.text((250 + wbar + 12, y + 21), f"{v + 1e-6:.1f}", font=B.font(27), fill=B.WHITE, anchor="lm")
        stdin.write(img.tobytes())


PANEL_SIZE_W, PANEL_SIZE_H = LV.PANEL_SIZE


def panel_for(sec, meta=None):
    """Ranking chapters show the stock's dividend chart; the yield chapter shows the ten yield bars."""
    if sec["symbol"] and sec["symbol"] != "BASKET":
        series = {int(a): v for a, v in metrics()[sec["symbol"]]["fy_divs"].items() if 2017 <= int(a) <= 2026}
        first = min(a for a, v in series.items() if v > 0)
        series = {a: v for a, v in series.items() if a >= first}
        return (lambda stdin, secs: B.chart_frames(series, stdin, secs), CHART_AT)
    if sec["symbol"] == "BASKET":
        names = {"COALINDIA": "Coal India", "RECLTD": "REC", "PFC": "PFC", "ITC": "ITC", "CESC": "CESC", "INFY": "Infosys",
                 "HCLTECH": "HCL Tech", "HUDCO": "HUDCO", "POWERGRID": "Power Grid", "HEROMOTOCO": "Hero MotoCorp"}
        rows = [(names[r["symbol"]], float(r["screener_yield_pct"])) for r in top10_rows() if r["symbol"] in names]
        return (lambda stdin, secs: yield_frames(rows, stdin, secs), 2.0)
    return None


def overlays_for(sec, work, meta=None):
    """The rank banner for ranking chapters (the chapter card itself is drawn by longform_video)."""
    if not sec["symbol"] or sec["symbol"] == "BASKET":
        return []
    top10 = {r["symbol"]: r for r in top10_rows()}
    rank = int(sec["card"][0][1:])
    banner_wide(rank, sec["card"][1], f"{float(top10[sec['symbol']]['screener_yield_pct']) + 1e-6:.1f}", work / "banner.png")
    return [(work / "banner.png", 40, 30, None, None)]


def top10_rows():
    return list(csv.DictReader(open(PROJECT / "data" / "top10.csv")))


def metrics():
    return {r["symbol"]: r for r in json.loads((PROJECT / "data" / "stocks_metrics.json").read_text())}


CFG.panel_for = panel_for
CFG.overlays_for = overlays_for


# ------------------------------------------------------------------ names other scripts import from here
# (make_recap_longform.py and make_exdiv_longform.py use these; keep them stable)
group_png = LV.group_png
card_png = LV.card_png
delayed = LV.delayed


def footer_wide(dest):
    LV.footer_png(FOOTER, dest)


def norm_wide(name):
    return LV.norm_clip(CFG, name)


def sections():
    return LV.read_sections(CFG.script)


def audio(ks):
    LV.audio(CFG, ks)


def video(only, force):
    LV.video(CFG, only, force)


def main():
    LV.main(CFG)


if __name__ == "__main__":
    main()
