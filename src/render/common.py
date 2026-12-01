"""Generic drawing and timing helpers, shared by every series' renderers (src/render).

Moved out of dividend-income-2026/tools/build_short.py, which re-imports these names, so existing callers keep working.
Series paths (footage, outputs, work folders) are not here: each series passes its own.
"""

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont  # noqa: F401  (re-exported for callers)

BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

ACCENT, WHITE, DIM, GREEN = (255, 214, 64), (255, 255, 255), (205, 210, 220), (120, 230, 150)

LEAD = 0.25  # seconds a line appears before the narrator's word
FPS = 30  # frame rate of every video; chart_frames counts its animation frames with it


def run(cmd, **kw):
    subprocess.run([str(c) for c in cmd], check=True, **kw)

def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout)

# --- native-script on-screen text (Hindi/Marathi in Devanagari, Gujarati in Gujarati script) --------------
# DejaVu has no Indic glyphs and Noto Devanagari/Gujarati have no Latin letters, so a line like
# "SBI ગોલ્ડ ETF: ₹62" is drawn as runs, each in the font that has its glyphs, on one shared baseline.
# font() returns a MixedFont: a plain DejaVu FreeTypeFont that also knows its Indic partners. ImageDraw's
# text / textlength / textbbox are wrapped below; they take the run path only for a MixedFont AND text with
# Indic characters, so every Latin-only line renders exactly as before. Fonts: src/render/fonts (SIL OFL).
FONT_DIR = Path(__file__).resolve().parent / "fonts"
INDIC = {"deva": (0x0900, 0x097F, "NotoSansDevanagari"), "gujr": (0x0A80, 0x0AFF, "NotoSansGujarati")}
_JOINERS = "‌‍"
_FONTS = {}


def _ttf(path, size):
    key = (str(path), size)
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.RAQM)
    return _FONTS[key]


class MixedFont(ImageFont.FreeTypeFont):
    def __init__(self, size, bold=True):
        super().__init__(BOLD if bold else REG, size)
        self.bold = bold

    def part(self, script):
        if script == "latn":
            return self
        weight = "Bold" if self.bold else "Regular"
        return _ttf(FONT_DIR / f"{INDIC[script][2]}-{weight}.ttf", self.size)


def _script(ch, prev):
    o = ord(ch)
    for name, (lo, hi, _) in INDIC.items():
        if lo <= o <= hi:
            return name
    if ch in _JOINERS or (ch == " " and prev in INDIC):  # a space stays with the Indic run before it
        return prev
    return "latn"


def has_indic(text):
    return any(_script(c, None) in INDIC for c in str(text))


def runs(text):
    """[(script, substring)] in order."""
    out, cur, buf = [], None, ""
    for ch in text:
        s = _script(ch, cur)
        if s != cur and buf:
            out.append((cur, buf))
            buf = ""
        cur, buf = s, buf + ch
    return out + ([(cur, buf)] if buf else [])


_orig_text, _orig_length, _orig_bbox = ImageDraw.ImageDraw.text, ImageDraw.ImageDraw.textlength, ImageDraw.ImageDraw.textbbox


def _mixed(font, text):
    return isinstance(font, MixedFont) and isinstance(text, str) and "\n" not in text and has_indic(text)


def _layout(draw, xy, text, font, anchor, stroke_width):
    """[(x, baseline_y, run_text, run_font)] for one line drawn at xy with a PIL-style anchor (e.g. "mm")."""
    anchor = anchor or "la"
    parts = [(t, font.part(s)) for s, t in runs(text)]
    widths = [_orig_length(draw, t, font=f) for t, f in parts]
    x = xy[0] - {"l": 0, "m": sum(widths) / 2, "r": sum(widths)}[anchor[0]]
    # baseline from the Latin font's metrics for the requested vertical anchor, as PIL would place it
    base = xy[1] + (font.getbbox("A", anchor="l" + anchor[1])[3] - font.getbbox("A", anchor="ls")[3])
    out = []
    for (t, f), w in zip(parts, widths):
        out.append((x, base, t, f))
        x += w
    return out


def _text(self, xy, text, fill=None, font=None, anchor=None, *args, **kw):
    if not _mixed(font, text):
        return _orig_text(self, xy, text, fill, font, anchor, *args, **kw)
    for x, y, t, f in _layout(self, xy, text, font, anchor, kw.get("stroke_width", 0)):
        _orig_text(self, (x, y), t, fill, f, "ls", *args, **kw)


def _textlength(self, text, font=None, *args, **kw):
    if not _mixed(font, text):
        return _orig_length(self, text, font, *args, **kw)
    return sum(_orig_length(self, t, font=font.part(s)) for s, t in runs(text))


def _textbbox(self, xy, text, font=None, anchor=None, *args, **kw):
    if not _mixed(font, text):
        return _orig_bbox(self, xy, text, font, anchor, *args, **kw)
    boxes = [_orig_bbox(self, (x, y), t, font=f, anchor="ls", stroke_width=kw.get("stroke_width", 0))
             for x, y, t, f in _layout(self, xy, text, font, anchor, kw.get("stroke_width", 0))]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


ImageDraw.ImageDraw.text, ImageDraw.ImageDraw.textlength, ImageDraw.ImageDraw.textbbox = _text, _textlength, _textbbox


def font(size, bold=True):
    key = ("mixed", size, bold)
    if key not in _FONTS:
        _FONTS[key] = MixedFont(size, bold)
    return _FONTS[key]

def wrap(draw, text, fnt, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=fnt) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + [line]

def chart_frames(series, dest_stdin, seconds, title="Dividend per share (₹), by fiscal year"):
    """Animated dividend-per-share bars, written as raw RGBA frames to ffmpeg's stdin."""
    cw, ch = 1000, 640
    years = list(series)
    top = max(series.values()) * 1.15
    n = int(seconds * FPS)
    for f in range(n):
        t = min(1.0, f / (FPS * 2.2))
        grow = 1 - (1 - t) ** 3
        img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, cw, ch), 36, fill=(8, 12, 22, 200))
        d.text((40, 24), title, font=font(34), fill=WHITE)
        base, plot_h = ch - 80, ch - 200
        bw = (cw - 80) / len(years)
        for i, y in enumerate(years):
            v = series[y]
            hgt = plot_h * v / top * grow
            x0 = 40 + i * bw + bw * 0.14
            last = i == len(years) - 1
            cx = x0 + bw * 0.36
            if v > 0:
                d.rounded_rectangle((x0, base - hgt, x0 + bw * 0.72, base), 8, fill=ACCENT if last else (90, 160, 255))
            d.text((cx, base + 8), f"'{str(y)[2:]}", font=font(30, False), fill=DIM, anchor="ma")
            if grow > 0.9:
                label = "none" if v == 0 else f"{v:.0f}" if v >= 100 else f"{v:.1f}"
                d.text((cx, base - hgt - 6), label, font=font(27), fill=WHITE if v else DIM, anchor="ms")
        dest_stdin.write(img.tobytes())

def line_start(timing, sentence, keyword):
    """When a line appears: the sentence start, or the keyword's estimated moment inside it."""
    s = timing["sentences"][sentence]
    if not keyword:
        return max(0.1, s["start"] - 0.05)
    pos = s["text"].find(keyword)
    if pos < 0:
        raise SystemExit(f"keyword {keyword!r} not in sentence {sentence}: {s['text']}")
    return max(0.1, s["start"] + pos / len(s["text"]) * (s["end"] - s["start"]) - LEAD)
