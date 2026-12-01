"""Build the 16:9 ex-dividend long form (scripts/00_longform_exdiv_hindi.md) with the dividend series' voice and look.

The renderer is src/render/longform_video.py (shared). This file holds only the ex-dividend series'
data (longform_sections.py) and its panels: the payout table, the dividend chart and the yield bars.

Usage (repo root):
  .venv-tts/bin/python exdiv-nov-2026/tools/make_exdiv_longform.py audio [0 1 2 ...]
  .venv-tts/bin/python exdiv-nov-2026/tools/make_exdiv_longform.py video [--only 3] [--force]
Output: exdiv-nov-2026/videos/00_longform_exdiv_hindi.mp4 (gitignored); prints YouTube chapters.
"""

import pathlib as _pl, sys as _sys
_REPO = next(p for p in _pl.Path(__file__).resolve().parents if (p / "src").is_dir())
_sys.path[:0] = [str(_REPO / "src" / "voice"), str(_REPO / "src" / "render")]  # shared modules, see src/README.md
import csv
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
REPO = PROJECT.parent
sys.path[:0] = [str(HERE), str(REPO / "dividend-income-2026" / "tools")]
import build_short as B  # noqa: E402
import longform_video as LV  # noqa: E402
from longform_sections import SECTIONS  # noqa: E402
from make_exdiv import CHART_TITLE, cash_series  # noqa: E402
import languages as LG  # noqa: E402

PW, PH = LV.PANEL_SIZE
FPS = LV.FPS
CHART_AT = 2.4

CFG = LV.Series(
    name="exdiv_nov_2026",
    script=PROJECT / "scripts" / "00_longform_exdiv_hindi.md",
    sections=SECTIONS,
    lang_dir=PROJECT / "assets" / "voiceover" / "longform",
    work=REPO / ".cache" / "exdiv_build" / "longform",
    out_dir=PROJECT / "videos",
    final_name="00_longform_exdiv_hindi.mp4",
    voice_params=LG.voice_params("hi"),
    tempo=1.1,
    footage=B.ASSETS / "videos",  # the dividend footage pool
    dim=0.25,
    text_after_card=True,  # text waits for the chapter card to clear
    footer="Not investment advice | Pre-tax | Past is not future",
)


def table_rows():
    with open(PROJECT / "data" / "exdiv_table.csv", newline="") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ panels
def table_frames(record, stdin, seconds):
    """The six payouts of one record date: name, ₹ a share, % of the share price; rows slide in."""
    rows = [r for r in table_rows() if r["record_date"] == record]
    for f in range(int(seconds * FPS)):
        t = f / FPS
        img = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, PW, PH), 36, fill=(8, 12, 22, 205))
        day = int(record[-2:])
        d.text((40, 24), f"Record date {day} Nov 2026", font=B.font(34), fill=B.WHITE)
        d.text((560, 92), "₹ / SHARE", font=B.font(26, False), fill=B.DIM, anchor="ma")
        d.text((840, 92), "% OF PRICE", font=B.font(26, False), fill=B.DIM, anchor="ma")
        for i, r in enumerate(rows):
            a = min(1.0, max(0.0, (t - 0.3 * i) / 0.4))
            if a <= 0:
                continue
            y = 140 + i * 80
            col = lambda c: (*c, int(255 * a))
            d.text((40, y + 26), r["name"].replace(" Energy & Mobility", "").replace(" Network", ""), font=B.font(34),
                   fill=col(B.WHITE), anchor="lm")
            amt = float(r["amount"])
            d.text((560, y + 26), f"{amt:g}" if amt == int(amt) else f"{amt:.2f}", font=B.font(36), fill=col(B.ACCENT), anchor="mm")
            d.text((840, y + 26), f"{float(r['payout_yield_pct']):.2f}%", font=B.font(36), fill=col(B.GREEN), anchor="mm")
        stdin.write(img.tobytes())


def yields_frames(stdin, seconds):
    """Payout yield (this dividend) and 12-month yield for all twelve, as paired bars."""
    rows = sorted(table_rows(), key=lambda r: -float(r["ttm_yield_pct"]))
    top = max(float(r["ttm_yield_pct"]) for r in rows) * 1.12
    for f in range(int(seconds * FPS)):
        grow = 1 - (1 - min(1.0, f / (FPS * 2.0))) ** 3
        img = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, PW, PH), 36, fill=(8, 12, 22, 205))
        d.text((40, 20), "Yield, % of share price", font=B.font(32), fill=B.WHITE)
        d.rounded_rectangle((560, 30, 584, 50), 5, fill=B.ACCENT)
        d.text((592, 40), "this dividend", font=B.font(22, False), fill=B.DIM, anchor="lm")
        d.rounded_rectangle((760, 30, 784, 50), 5, fill=(90, 160, 255))
        d.text((792, 40), "12 months", font=B.font(22, False), fill=B.DIM, anchor="lm")
        for i, r in enumerate(rows):
            y = 76 + i * 46
            name = r["name"].replace(" Energy & Mobility", "").replace(" Network", "").replace(" Beverages", " Bev.").replace(" Fasteners", "")
            d.text((40, y + 19), name, font=B.font(24, False), fill=B.DIM, anchor="lm")
            ttm, pay = float(r["ttm_yield_pct"]), float(r["payout_yield_pct"])
            full = (PW - 380) * grow
            d.rounded_rectangle((270, y + 4, 270 + max(4, full * ttm / top), y + 34), 7, fill=(90, 160, 255))
            d.rounded_rectangle((270, y + 4, 270 + max(4, full * pay / top), y + 34), 7, fill=B.ACCENT)
            if grow > 0.9:
                d.text((270 + full * ttm / top + 12, y + 19), f"{ttm:.2f}", font=B.font(24), fill=B.WHITE, anchor="lm")
        stdin.write(img.tobytes())


def panel_for(sec, meta=None):
    """(frames_fn, delay): the chart appears after the chapter card, or 0.6 s in when a chapter has no card."""
    panel = sec.get("panel")
    if not panel:
        return None
    delay = CHART_AT if sec.get("card") else 0.6
    if panel[0] == "table":
        return (lambda stdin, secs: table_frames(panel[1], stdin, secs), delay)
    if panel[0] == "yields":
        return (yields_frames, delay)
    series = cash_series(panel[1])
    first = min(y for y, v in series.items() if v > 0)
    series = {y: v for y, v in series.items() if y >= first}
    return (lambda stdin, secs: B.chart_frames(series, stdin, secs, CHART_TITLE), delay)


CFG.panel_for = panel_for


def main():
    LV.main(CFG)


if __name__ == "__main__":
    main()
