"""9:16 deep-dive shorts (~50 s, four sections, one panel each) for any series, driven by JSON.

Two kinds of config:
  stocks  (--stocks PATH, e.g. dividend-income-2026/data/deep_dives/stocks.json): one entry per stock with its
          figures; the four panels are fixed (5-year bars, 2026 payouts, stat tiles, fiscal-year dividends) and each
          variant reorders them (variant_order). Labels, footer, languages and folders are in the same file.
  topics  (--topics PATH, e.g. gold-2026/data/deep_dives/topics.json): one entry per topic with four panel specs
          {"type": "tiles" | "hbars" | "vbars" | "none", "title", "items", "note"}; any text may be {lang: text}.
Both files name their folders (repo-relative): "scripts", "voice", "out". Stock scripts and voice folders use the
long language name (05_castrol_india_hindi.md, voiceover/hindi/), topics the code (08_bond_yield_hi.md, voiceover/hi/).
Each script has four '### [m:ss] title' sections with a **VO:** line and an **On-screen text:** line (lines split
by ' · ', or ' | ' for topics). Speaker and tempo per language: src/config/languages.json.

  deep_dive.py audio|video --stocks PATH --stock CODE --lang hi|mr|gu [--variant v1|v2|v3]
  deep_dive.py audio|video --topics PATH --topic CODE --lang hi|en|mr|gu [--variant v1|v2]
audio voices the four sections (missing takes are rendered on CPU; take_worker.py --deep renders them faster);
video draws the panels over the footage and joins them into <out>/<code>[_v2|_v3]_<lang>.mp4.
Series wrappers: dividend-income-2026/tools/make_deep_dive.py, gold-2026/tools/make_gold_deep_dive.py.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent  # src/render
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO / "src" / "voice")]
import shorts as B  # noqa: E402  (src/render/shorts.py)
import languages as LG  # noqa: E402
from timing import build_text, sentences_of  # noqa: E402

# Stock mode state, set by load_stocks(): the config, its stocks, panel labels and variant order.
CONFIG = STOCKS = VARIANT_ORDER = LBL = None
SHORT = CFG = WORK = None


def load_stocks(path):
    """Read a stocks config (see the module doc). Call before set_stock()."""
    global CONFIG, STOCKS, VARIANT_ORDER, LBL
    CONFIG = json.loads(Path(path).read_text(encoding="utf-8"))
    STOCKS = {code: dict(v, payouts=[tuple(x) for x in v["payouts"]], fy=[tuple(x) for x in v["fy"]])
              for code, v in CONFIG["stocks"].items()}
    # Panel order per variant: 0 = 5-year bars, 1 = 2026 dividend bars, 2 = stat tiles, 3 = FY dip.
    VARIANT_ORDER = CONFIG["variant_order"]
    LBL = CONFIG["labels"]  # the fixed panel labels
    return CONFIG


def set_stock(code):
    """Point the module at one stock (its scripts, voice folder, work folder, panel figures)."""
    global SHORT, CFG, WORK
    SHORT, CFG = code, STOCKS[code]
    WORK = REPO / ".cache" / "deep_dive" / SHORT


W, H, FPS = B.W, B.H, B.FPS
# Speaker, tempo and folder name per language: src/config/languages.json (English is topic mode only).
LANGS = {c: dict(file=LG.name(c), params=LG.voice_params(c), tempo=LG.tempo(c)) for c in LG.CODES}

# ------------------------------------------------------------------ topic mode
# Any series can make deep dives without a stock: --topics PATH points at a JSON like
# gold-2026/data/deep_dives/topics.json, with "scripts", "voice", "out" folders (repo-relative), "total", a
# "header" and "footer" per language, and per topic: rank, name (per language), clips, and four "panels", one per
# script section. A panel is {"type": "tiles" | "hbars" | "vbars" | "none", "title": ..., "items": [...]}; any text
# in it may be a {lang: text} dict. Scripts are <scripts>/<code>[_v2]_<lang>.md with lang = hi/en/mr/gu, the
# on-screen items split on " | " (or " · "), and the voice uses each language's own text path (timing TEXT_LANG).
TOPICS = None  # the loaded topics JSON in topic mode


def set_topic(path, code):
    global TOPICS, SHORT, CFG, WORK
    TOPICS = json.loads(Path(path).read_text(encoding="utf-8"))
    SHORT, CFG = code, TOPICS["topics"][code]
    WORK = REPO / ".cache" / "deep_dive" / SHORT


def tr(x, lang):
    """A panel text: plain, or {lang: text}."""
    return x.get(lang, x.get("en", "")) if isinstance(x, dict) else x



def suffix(variant):
    return "" if variant == "v1" else f"_{variant}"


def script_path(lang, variant="v1"):
    if TOPICS:
        return REPO / TOPICS["scripts"] / f"{SHORT}{suffix(variant)}_{lang}.md"
    return REPO / CONFIG["scripts"] / f"{SHORT}{suffix(variant)}_{LANGS[lang]['file']}.md"


def sections(lang, variant="v1"):
    """[{'vo': spoken text, 'lines': on-screen lines}] in script order."""
    s = script_path(lang, variant).read_text(encoding="utf-8")
    out = []
    for block in re.split(r"^### \[", s, flags=re.M)[1:]:
        vo = re.search(r'\*\*VO:\*\* "(.*?)"', block, re.S).group(1)
        onscreen = re.search(r"\*\*On-screen text:\*\* (.*)", block).group(1).strip()
        if TOPICS:
            onscreen = onscreen.strip('"').replace(" | ", " · ")
        out.append(dict(vo=" ".join(vo.split()), lines=[x.strip() for x in onscreen.split(" · ")]))
    return out


def vo_dir(lang, variant="v1"):
    if TOPICS:
        return REPO / TOPICS["voice"] / lang / "deep_dives" / f"{SHORT}{suffix(variant)}"
    return REPO / CONFIG["voice"] / LANGS[lang]["file"] / "deep_dives" / f"{SHORT}{suffix(variant)}"


def audio(lang, variant="v1"):
    cfg = LANGS[lang]
    work = vo_dir(lang, variant)
    (work / "takes").mkdir(parents=True, exist_ok=True)
    for k, sec in enumerate(sections(lang, variant)):
        text_lang = lang if TOPICS else "hindi"  # stocks keep the legacy text path (their cached takes)
        meta = build_text(sec["vo"], cfg["params"], cfg["tempo"], work / "takes", work / f"L{k}.wav", text_lang)
        (work / f"L{k}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"L{k}: {meta['duration']:.1f}s, {len(meta['sentences'])} sentences", flush=True)


def voice_items(variants, langs):
    """(sentences, Parler params) for every section of the current stock's (or topic's) scripts, for
    take_worker.py --deep. Topics use each language's own text path, stocks the legacy one."""
    for lang in langs:
        for v in variants:
            for sec in sections(lang, v):
                yield sentences_of(sec["vo"], lang if TOPICS else "hindi"), LANGS[lang]["params"]


# ------------------------------------------------------------------ panels
PANEL = (40, 380, W - 40, 1160)   # the visual card
TEXT = (40, 1200, W - 40, 1640)   # the on-screen text card
TOP = (40, 130, W - 40, 340)      # the header card


def fit_font(text, max_w, start, bold=True):
    size = start
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    while size > 24 and d.textlength(text, font=B.font(size, bold)) > max_w:
        size -= 2
    return B.font(size, bold)


def bars_v(d, items, box, maxv, color=B.GREEN):
    """Vertical bars inside box (x0, y0, x1, y1); items = [(label, value, value_text)]."""
    x0, y0, x1, y1 = box
    n = len(items)
    slot = (x1 - x0) / n
    bw = slot * 0.55
    for i, (label, v, vtext) in enumerate(items):
        cx = x0 + slot * (i + 0.5)
        h = (y1 - y0 - 90) * v / maxv
        d.rounded_rectangle((cx - bw / 2, y1 - 50 - h, cx + bw / 2, y1 - 50), 12, fill=color)
        d.text((cx, y1 - 50 - h - 14), vtext, font=B.font(38), fill=B.WHITE, anchor="mb")
        d.text((cx, y1 - 18), label, font=B.font(30, False), fill=B.DIM, anchor="mm")


def hbars(d, items, box, maxv):
    """Horizontal bars: items = [(label, value, value_text, colour)]."""
    x0, y0, x1, y1 = box
    row = (y1 - y0) / len(items)
    for i, (label, v, vtext, col) in enumerate(items):
        y = y0 + row * (i + 0.5)
        d.text((x0, y), label, font=B.font(34, False), fill=B.DIM, anchor="lm")
        bx = x0 + 330
        w = (x1 - bx - 150) * v / maxv
        d.rounded_rectangle((bx, y - 28, bx + w, y + 28), 14, fill=col)
        d.text((bx + w + 16, y), vtext, font=B.font(40), fill=B.WHITE, anchor="lm")


def tile(d, box, label, value, sub=None):
    d.rounded_rectangle(box, 30, fill=(20, 28, 44, 235))
    x0, y0, x1, y1 = box
    d.text(((x0 + x1) / 2, y0 + 50), label, font=B.font(34, False), fill=B.DIM, anchor="mm")
    d.text(((x0 + x1) / 2, (y0 + y1) / 2 + 10), value, font=fit_font(value, x1 - x0 - 40, 96), fill=B.ACCENT, anchor="mm")
    if sub:
        d.text(((x0 + x1) / 2, y1 - 45), sub, font=fit_font(sub, x1 - x0 - 40, 30, bold=False), fill=B.DIM, anchor="mm")


def draw_spec(d, spec, lang):
    """A topic panel inside PANEL (see the topic-mode note at the top)."""
    px0, py0, px1, py1 = PANEL
    kind, items = spec.get("type", "none"), spec.get("items", [])
    if spec.get("title"):
        d.text((W / 2, py0 + 50), tr(spec["title"], lang), font=fit_font(tr(spec["title"], lang), px1 - px0 - 60, 38),
               fill=B.WHITE, anchor="mm")
    if kind == "tiles":  # 1-4 tiles: [label, value, sub]
        n = len(items)
        boxes = ([(px0 + 40, py0 + 110, px1 - 40, py1 - 60)] if n == 1 else
                 [(px0 + 40, py0 + 110, px0 + 500, py1 - 60), (px1 - 500, py0 + 110, px1 - 40, py1 - 60)] if n == 2 else
                 [(px0 + 40, py0 + 60, px0 + 500, py0 + 360), (px1 - 500, py0 + 60, px1 - 40, py0 + 360),
                  (px0 + 40, py0 + 400, px0 + 500, py0 + 700), (px1 - 500, py0 + 400, px1 - 40, py0 + 700)][:n])
        for box, it in zip(boxes, items):
            tile(d, box, tr(it[0], lang), tr(it[1], lang), tr(it[2], lang) if len(it) > 2 else None)
    elif kind == "hbars":  # [label, value, value_text, optional [r, g, b]]
        top = max(it[1] for it in items) * 1.12 or 1
        cols = [B.ACCENT, (90, 160, 255), (150, 150, 160), B.GREEN]
        hbars(d, [(tr(it[0], lang), it[1], tr(it[2], lang), tuple(it[3]) if len(it) > 3 else cols[i % 4])  # optional [r, g, b]
                   for i, it in enumerate(items)],
              (px0 + 50, py0 + 110, px1 - 50, py1 - 60), maxv=top)
    elif kind == "vbars":  # [label, value, value_text]
        bars_v(d, [(tr(it[0], lang), it[1], tr(it[2], lang)) for it in items], (px0 + 60, py0 + 110, px1 - 60, py1 - 40),
               maxv=max(it[1] for it in items) * 1.15 or 1, color=B.ACCENT)
    if spec.get("note"):
        d.text((W / 2, py1 - 8), tr(spec["note"], lang), font=B.font(30, False), fill=B.DIM, anchor="mm")


def draw_panel(k, lines, dest, name_line, lang=None):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(TOP, 40, fill=(8, 12, 22, 215))
    header = (tr(TOPICS["header"], lang).format(rank=CFG["rank"], total=TOPICS["total"]) if TOPICS
              else LBL["header"].format(rank=CFG["rank"], total=CONFIG["total"]))
    d.text((W / 2, 175), header, font=B.font(40), fill=B.ACCENT, anchor="mm")
    d.text((W / 2, 262), name_line, font=fit_font(name_line, W - 120, 60), fill=B.WHITE, anchor="mm")

    d.rounded_rectangle(PANEL, 40, fill=(8, 12, 22, 215))
    px0, py0, px1, py1 = PANEL
    if TOPICS:
        draw_spec(d, CFG["panels"][k], lang)
    elif k == 0:  # the 5-year result against the FD
        hbars(d, [(LBL["stock"], CFG["worth"], f"₹{CFG['worth']:.2f} L", B.GREEN),
                  (LBL["fd"], CFG["fd"], f"₹{CFG['fd']:.2f} L", (150, 150, 160))],
              (px0 + 50, py0 + 110, px1 - 50, py1 - 60), maxv=max(CFG["worth"], CFG["fd"]) * 1.12)
        d.text((W / 2, py0 + 50), LBL["five_year"], font=B.font(38), fill=B.WHITE, anchor="mm")
    elif k == 1:  # 2026 payouts and price
        pays = CFG["payouts"]
        d.text((W / 2, py0 + 50), CFG["payout_title"], font=B.font(38), fill=B.WHITE, anchor="mm")
        bars_v(d, [(m, v, f"₹{v:g}") for m, v in pays], (px0 + 60, py0 + 110, px1 - 60, py1 - 40),
               maxv=max(v for _, v in pays) * 1.15)
        d.text((W / 2, py1 - 8), CFG["payout_note"], font=B.font(30, False), fill=B.DIM, anchor="mm")
    elif k == 2:  # size and returns
        tile(d, (px0 + 40, py0 + 60, px0 + 500, py0 + 360), LBL["mcap"], f"₹{CFG['mcap']:,} cr", LBL["mcap_sub"])
        tile(d, (px1 - 500, py0 + 60, px1 - 40, py0 + 360), LBL["roe"], CFG["roe"], LBL["roe_sub"])
        tile(d, (px0 + 40, py0 + 400, px0 + 500, py0 + 700), LBL["roce"], CFG["roce"], LBL["roce_sub"])
        tile(d, (px1 - 500, py0 + 400, px1 - 40, py0 + 700), LBL["buyers"], CFG["buyers"], LBL["buyers_sub"])
    elif k == 3:  # dividends by fiscal year
        fy = CFG["fy"]
        d.text((W / 2, py0 + 50), CFG.get("fy_title", LBL["fy_title"]), font=B.font(38), fill=B.WHITE, anchor="mm")
        bars_v(d, [(lab, v, f"₹{v:.1f}") for lab, v in fy], (px0 + 90, py0 + 110, px1 - 90, py1 - 40),
               maxv=max(v for _, v in fy) * 1.15 or 1, color=(230, 150, 90))
        d.text((W / 2, py1 - 8), CFG["fy_note"], font=B.font(30, False), fill=B.DIM, anchor="mm")

    d.rounded_rectangle(TEXT, 40, fill=(8, 12, 22, 215))
    tx0, ty0, tx1, ty1 = TEXT
    row = (ty1 - ty0 - 60) / max(1, len(lines))
    for i, line in enumerate(lines):
        y = ty0 + 60 + row * (i + 0.5)
        d.text((W / 2, y), line, font=fit_font(line, tx1 - tx0 - 60, 64), fill=B.WHITE if i else B.ACCENT, anchor="mm")
    footer = tr(TOPICS["footer"], lang) if TOPICS else CONFIG["footer"]
    d.text((W / 2, H - 60), footer, font=B.font(28, False),
           fill=(230, 230, 235, 255), anchor="mm")
    img.save(dest)


def video(lang, variant="v1"):
    work = WORK / variant / lang
    work.mkdir(parents=True, exist_ok=True)
    secs = sections(lang, variant)
    parts = []
    for k, sec in enumerate(secs):
        meta = json.loads((vo_dir(lang, variant) / f"L{k}.json").read_text(encoding="utf-8"))
        dur = meta["duration"] + 0.3
        panel = work / f"panel_{k}.png"
        if TOPICS:  # a topic's v2 is a different hook, not a reordering: panels stay in script order
            draw_panel(k, sec["lines"], panel, tr(CFG["name"], lang), lang)
        else:
            draw_panel(VARIANT_ORDER[variant][k], sec["lines"], panel, CFG["name"])
        clip = B.norm_clip(CFG["clips"][k % len(CFG["clips"])], 16)
        dest = work / f"sec_{k}.mp4"
        cmd = ["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", clip, "-i", vo_dir(lang, variant) / f"L{k}.wav",
               "-loop", "1", "-i", panel, "-filter_complex",
               f"[0:v]trim=duration={dur:.3f},setpts=PTS-STARTPTS,fps={FPS},drawbox=x=0:y=0:w={W}:h={H}:color=black@0.25:t=fill[bg];"
               f"[2:v]format=rgba,fade=in:st=0:d=0.3:alpha=1,fade=out:st={dur - 0.3:.3f}:d=0.3:alpha=1[ov];"
               f"[bg][ov]overlay=0:0[v]",
               "-map", "[v]", "-map", "1:a", "-af", "apad=pad_dur=0.3", "-t", f"{dur:.3f}", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
               "-ac", "2", str(dest)]
        B.run(cmd)
        parts.append(dest)
        print(f"  section {k}: {dur:.1f}s", flush=True)
    listing = work / "concat.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in parts))
    out = REPO / (TOPICS or CONFIG)["out"]
    out.mkdir(parents=True, exist_ok=True)
    final = out / f"{SHORT}{suffix(variant)}_{lang}.mp4"
    B.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing, "-c:v", "copy",
           "-af", "loudnorm=I=-16:TP=-1.5:LRA=9", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", str(final)])
    print(f"{final}  {B.duration(final):.1f}s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["audio", "video"])
    ap.add_argument("--lang", required=True, choices=sorted(LANGS))
    ap.add_argument("--variant", default="v1")
    ap.add_argument("--stocks", help="stocks JSON (e.g. dividend-income-2026/data/deep_dives/stocks.json); --stock picks one")
    ap.add_argument("--stock")
    ap.add_argument("--topics", help="topics JSON (e.g. gold-2026/data/deep_dives/topics.json); --topic picks one")
    ap.add_argument("--topic")
    args = ap.parse_args()
    if args.topics:
        set_topic(args.topics, args.topic)
    elif args.stocks:
        load_stocks(args.stocks)
        if args.stock not in STOCKS:
            ap.error(f"--stock must be one of {sorted(STOCKS)}")
        if args.variant not in VARIANT_ORDER:
            ap.error(f"--variant must be one of {sorted(VARIANT_ORDER)}")
        if args.lang not in CONFIG["langs"]:
            ap.error(f"{args.lang} is not in this config's langs {CONFIG['langs']}")
        set_stock(args.stock)
    else:
        ap.error("give --stocks PATH --stock CODE or --topics PATH --topic CODE")
    audio(args.lang, args.variant) if args.mode == "audio" else video(args.lang, args.variant)


if __name__ == "__main__":
    main()
