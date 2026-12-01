"""Shared thumbnail helpers for every series: a darkened footage frame, fitted headlines, labelled pills, name slots.

Used by make_thumbnails.py (dividend long form and shorts covers), make_thumbnails_ab.py (dividend A/B variants) and
exdiv-nov-2026/tools/make_thumbnails.py (ex-dividend variants). Each series keeps its own variants (what the thumbnail
says); this module holds how things are drawn, so the look stays the same across series.

  frame(clip, w, h, t=2)            footage frame, cover-cropped, blurred and darkened, as RGB
  fit(d, text, size, width)         the largest size (down to 20 px) at which text fits in width
  line(d, xy, text, size, color, anchor, stroke)       outlined headline
  line_fit(d, xy, text, size, color, anchor, stroke, canvas_w)   headline shrunk to stay inside the canvas
  pill(d, cx, cy, text, size, fg, bg, pad)             text on a rounded label
  pill_fit(d, cx, cy, text, size, fg, bg, canvas_w)    label shrunk to stay inside the canvas
  mystery_bar(d, x0, y0, x1, y1, text, size)           a white slot that hides a name
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_short as B  # noqa: E402

ACCENT, WHITE, GREEN, RED = B.ACCENT, B.WHITE, B.GREEN, (255, 120, 110)
FOOTAGE = B.ASSETS / "videos"
BG_WORK = B.WORK / "thumb_bg.png"


def frame(clip, w, h, t=2, footage=FOOTAGE):
    """A frame of one footage clip at second t, cover-cropped to w x h, blurred and darkened."""
    BG_WORK.parent.mkdir(parents=True, exist_ok=True)
    B.run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", footage / f"{clip}.mp4", "-frames:v", 1, BG_WORK])
    im = Image.open(BG_WORK).convert("RGB")
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1))
    x, y = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((x, y, x + w, y + h)).filter(ImageFilter.GaussianBlur(2.5))
    im = ImageEnhance.Brightness(im).enhance(0.42)
    return ImageEnhance.Color(im).enhance(1.15)


def fit(d, text, size, width, bold=True):
    while d.textlength(text, font=B.font(size, bold)) > width and size > 20:
        size -= 4
    return size


def line(d, xy, text, size, color, anchor="mm", stroke=10):
    d.text(xy, text, font=B.font(size), fill=color, anchor=anchor, stroke_width=stroke, stroke_fill=(0, 0, 0))


def line_fit(d, xy, text, size, color, anchor="mm", stroke=10, canvas_w=1280):
    """line(), shrunk so the text stays inside the canvas."""
    x = xy[0]
    room = (canvas_w - x - 40) if anchor == "lm" else 2 * min(x, canvas_w - x) - 60
    line(d, xy, text, fit(d, text, size, room), color, anchor=anchor, stroke=stroke)


def pill(d, cx, cy, text, size, fg, bg=(0, 0, 0, 200), pad=34):
    f = B.font(size)
    w = d.textlength(text, font=f)
    d.rounded_rectangle((cx - w / 2 - pad, cy - size * 0.85, cx + w / 2 + pad, cy + size * 0.85), size, fill=bg)
    d.text((cx, cy), text, font=f, fill=fg, anchor="mm")


def pill_fit(d, cx, cy, text, size, fg, bg=(0, 0, 0, 200), canvas_w=1280):
    """pill(), shrunk so the label stays inside the canvas."""
    pill(d, cx, cy, text, fit(d, text, size, 2 * min(cx, canvas_w - cx) - 140), fg, bg=bg)


def mystery_bar(d, x0, y0, x1, y1, text="?????????", size=70):
    """A white slot that hides a name."""
    d.rounded_rectangle((x0, y0, x1, y1), 24, fill=(255, 255, 255, 235))
    d.text(((x0 + x1) / 2, (y0 + y1) / 2 + 4), text, font=B.font(size), fill=(40, 40, 40), anchor="mm")
