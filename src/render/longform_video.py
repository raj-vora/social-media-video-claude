"""Generic 16:9 longform renderer, shared by every series (dividend, ex-dividend, gold, ...).

A longform video is a script (### [m:ss–m:ss] sections with **VO:** lines) plus a list of section specs. Each spec:
  title   chapter title (from the script; only used for the printed chapter times)
  card    (big, small) chapter card shown for the first two seconds, or None
  clips   footage names under the series' footage folder, cycled in order (e.g. "savings/savings_01")
  groups  on-screen text: (sentence_index, [lines]) or (sentence_index, [lines], keyword). A group appears when
          the narrator reaches that sentence (or keyword, a substring of the spoken sentence) and stays until the next.
  plus any series-specific keys (read by that series' panel_for / overlays_for functions).

A series supplies a Series(...) config. The series keeps its own data and its own right-hand panel (a chart, a table,
...); everything else (voice per section, footage, text cards, footer, joining, loudness, chapter times) is here.

Pipeline:
  audio [k ...]          voice sections -> <lang_dir>/L<k>.wav and L<k>.json (sentence times). Uses the shared
                         sentence cache, so run the longform voice workers first (src/voice/
                         run_longform_voice.sh) or let this step render the missing takes.
  video [--only k] [--force]   render sections, join, one loudness pass, print YouTube chapter times.

A series' script calls main(cfg). See make_longform.py (dividend) and make_exdiv_longform.py (ex-dividend).
"""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent  # src/render
REPO = next(p for p in HERE.parents if (p / "src").is_dir())
sys.path[:0] = [str(HERE), str(REPO / "src" / "voice")]
import common as B  # noqa: E402  (shared drawing helpers)

W, H, FPS, GAP = 1920, 1080, 30, 0.3
PANEL_XY = (880, 260)   # right-hand panel position
PANEL_SIZE = (1000, 640)
TEXT_XY = (60, 250)     # on-screen text cards
FOOTER_Y = 1000
CARD_TEXT_WAIT = 2.35   # text waits for the chapter card to clear when text_after_card is set


@dataclass
class Series:
    name: str                 # short id, e.g. "dividend_top10"
    script: Path              # the longform script
    sections: list            # section specs (see module doc)
    lang_dir: Path            # voice folder: L<k>.wav / L<k>.json / takes/
    work: Path                # build folder (clips, section mp4s, joined file)
    out_dir: Path             # final video folder
    final_name: str           # final mp4 name
    voice_params: dict        # Parler params, e.g. {"speaker": "Aman"}
    text_lang: str = "hindi"  # voice text path: "hindi" (legacy) or the script's own code hi / mr / gu / en
    tempo: float = 1.1
    footage: Path = None  # the series' footage folder (required; each series sets it)
    dim: float = 0.22         # black overlay on the footage (0 = none)
    text_after_card: bool = False  # clamp text to start after the chapter card
    footer: str = "Not investment advice | Pre-tax | Past is not future"
    panel_for: object = None  # callable(sec, meta) -> None or (frames_fn(stdin, seconds), delay_seconds)
    overlays_for: object = None  # callable(sec, work_dir, meta) -> [(png, x, y, fade_in, fade_out)]


# ------------------------------------------------------------------ script
def read_sections(script):
    """(time, title, vo) for every ### section of the script, in order."""
    s = Path(script).read_text(encoding="utf-8")
    return [(t, title, " ".join(vo.split()))
            for t, title, vo in re.findall(r"^### \[(.*?)\] (.*?)\n\*\*VO:\*\* \"(.*?)\"\n", s, re.M | re.S)]


def check_sections(cfg):
    secs = read_sections(cfg.script)
    assert len(secs) == len(cfg.sections), f"script has {len(secs)} sections, the series spec {len(cfg.sections)}"
    return secs


# ------------------------------------------------------------------ audio
def audio(cfg, ks):
    from timing import build_text
    secs = read_sections(cfg.script)
    takes = cfg.lang_dir / "takes"
    takes.mkdir(parents=True, exist_ok=True)
    for k in ks:
        meta = build_text(secs[k][2], cfg.voice_params, cfg.tempo, takes, cfg.lang_dir / f"L{k}.wav", cfg.text_lang)
        (cfg.lang_dir / f"L{k}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"L{k} {secs[k][1]}: {meta['duration']:.1f}s, {len(meta['sentences'])} sentences", flush=True)


# ------------------------------------------------------------------ overlays
def group_png(lines, dest, width=740):  # plate ends at x=860, left of the chart panel (x=880)
    first, rest = B.font(54), B.font(46)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    rows = []
    for i, ln in enumerate(lines):
        f = first if i == 0 else rest
        for part in B.wrap(probe, ln, f, width):
            rows.append((part, f, B.ACCENT if i == 0 else B.WHITE, 66 if i == 0 else 58))
    h = sum(r[3] for r in rows) + 44
    img = Image.new("RGBA", (width + 60, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, width + 60, h), 28, fill=(0, 0, 0, 150))
    y = 22
    for text, f, color, step in rows:
        d.text((30, y), text, font=f, fill=color)
        y += step
    img.save(dest)


def card_png(big, small, dest):
    """Chapter card: a large label (rank, or a short tag) over a title."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((360, 330, W - 360, 750), 60, fill=(0, 0, 0, 185))
    d.text((W / 2, 480), big, font=B.font(190), fill=B.ACCENT, anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0, 255))
    size = 96  # shrink a long title until it fits inside the plate
    while size > 40 and d.textlength(small, font=B.font(size)) > W - 2 * 400:
        size -= 4
    d.text((W / 2, 660), small, font=B.font(size), fill=B.WHITE, anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0, 255))
    img.save(dest)


def footer_png(text, dest):
    img = Image.new("RGBA", (W, 70), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((420, 6, W - 420, 64), 26, fill=(0, 0, 0, 150))
    d.text((W / 2, 35), text, font=B.font(28, False), fill=(240, 240, 240, 255), anchor="mm")
    img.save(dest)


def delayed(frames_fn, delay, w=PANEL_SIZE[0], h=PANEL_SIZE[1]):
    """Transparent frames for `delay` seconds, then the series' animation."""
    def run(stdin, seconds):
        blank = bytes(w * h * 4)
        for _ in range(int(delay * FPS)):
            stdin.write(blank)
        frames_fn(stdin, max(0.1, seconds - delay))
    return run


def norm_clip(cfg, name):
    """A footage clip scaled and cropped to 16:9, 16 s, cached in the build folder."""
    dest = cfg.work / "clips" / f"{name.replace('/', '_')}.mp4"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        B.run(["ffmpeg", "-v", "error", "-y", "-i", cfg.footage / f"{name}.mp4", "-t", 16, "-an",
               "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},eq=brightness=-0.14:saturation=1.1",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", 22, "-pix_fmt", "yuv420p", dest])
    return dest


# ------------------------------------------------------------------ generic panels
def bars_frames(rows, title, fmt="{:,.0f}"):
    """Generic right-hand panel: labelled horizontal bars that grow in. rows = [(label, value), ...]."""
    def run(stdin, seconds):
        cw, ch = PANEL_SIZE
        top = max(v for _, v in rows) * 1.12
        for f in range(int(seconds * FPS)):
            grow = 1 - (1 - min(1.0, f / (FPS * 2.0))) ** 3
            img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((0, 0, cw, ch), 36, fill=(8, 12, 22, 205))
            d.text((40, 22), title, font=B.font(34), fill=B.WHITE)
            for i, (name, v) in enumerate(rows):
                y = 100 + i * 110
                d.text((40, y + 14), name, font=B.font(30, False), fill=B.DIM, anchor="lm")
                wbar = (cw - 330) * v / top * grow  # leave room for the value label
                d.rounded_rectangle((40, y + 34, 40 + max(6, wbar), y + 74), 10, fill=B.ACCENT if i == 0 else (90, 160, 255))
                if grow > 0.9:
                    d.text((52 + wbar, y + 54), fmt.format(v), font=B.font(30), fill=B.WHITE, anchor="lm")
            stdin.write(img.tobytes())
    return run


def pairs_frames(rows, title, names, fmt="{:,.1f}"):
    """Generic right-hand panel: two bars per row (e.g. gold vs Sensex per period) that grow in.
    rows = [(label, a, b), ...]; names = (legend a, legend b). Fits up to 5 rows."""
    def run(stdin, seconds):
        cw, ch = PANEL_SIZE
        top = max(max(a, b) for _, a, b in rows) * 1.15
        colors = (B.ACCENT, (90, 160, 255))
        for f in range(int(seconds * FPS)):
            grow = 1 - (1 - min(1.0, f / (FPS * 2.0))) ** 3
            img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((0, 0, cw, ch), 36, fill=(8, 12, 22, 205))
            d.text((40, 22), title, font=B.font(34), fill=B.WHITE)
            x = 40
            for name, c in zip(names, colors):  # legend
                d.rounded_rectangle((x, 78, x + 26, 100), 6, fill=c)
                d.text((x + 36, 89), name, font=B.font(26, False), fill=B.DIM, anchor="lm")
                x += 60 + d.textlength(name, font=B.font(26, False))
            step = min(120, (ch - 130) // max(1, len(rows)))
            for i, (name, *vals) in enumerate(rows):
                y = 125 + i * step
                d.text((40, y + 10), name, font=B.font(28, False), fill=B.DIM, anchor="lm")
                for j, v in enumerate(vals):
                    yy = y + 26 + j * 38
                    wbar = (cw - 330) * max(0, v) / top * grow
                    d.rounded_rectangle((40, yy, 40 + max(6, wbar), yy + 30), 8, fill=colors[j])
                    if grow > 0.9:
                        d.text((52 + wbar, yy + 15), fmt.format(v), font=B.font(26), fill=B.WHITE, anchor="lm")
            stdin.write(img.tobytes())
    return run


def groups_from_script(script, text_lang="hindi", per=2):
    """On-screen text groups for every section, read from the script's **On-screen text:** lines, so a series
    needs no hand-typed text. Items are split on "|" (and "||"); each section's items are shown `per` at a time,
    spread evenly over that section's sentences. Returns one list of groups per section."""
    from timing import sentences_of
    s = Path(script).read_text(encoding="utf-8")
    blocks = re.findall(r'^### \[.*?\] .*?\n\*\*VO:\*\* "(.*?)"\n\*\*On-screen text:\*\* "(.*?)"', s, re.M | re.S)
    out = []
    for vo, ost in blocks:
        # "a | b || c | d" is a table: "||" separates rows and each row stays one line ("a | b")
        sep = r"\s*\|\|\s*" if "||" in ost else r"\s*\|\s*"
        items = [x.strip() for x in re.split(sep, ost) if x.strip()]
        chunks = [items[i:i + per] for i in range(0, len(items), per)]
        n = max(1, len(sentences_of(" ".join(vo.split()), text_lang)))
        groups = []
        for j, c in enumerate(chunks):
            at = min(n - 1, round(j * n / len(chunks)))
            if groups and groups[-1][0] == at:  # more chunks than sentences: show them together
                groups[-1] = (at, groups[-1][1] + c)
            else:
                groups.append((at, c))
        out.append(groups)
    return out


# ------------------------------------------------------------------ video
def keyword_time(meta, keyword):
    """On-screen moment of a keyword: the first sentence that contains it, placed inside that sentence."""
    for i, s in enumerate(meta["sentences"]):
        if keyword in s["text"]:
            return B.line_start(meta, i, keyword)
    raise SystemExit(f"keyword {keyword!r} not found in the narration")


def group_time(meta, g):
    """When a text group appears. g = (sentence_index, lines[, keyword]) or (None, lines, keyword)."""
    keyword = g[2] if len(g) > 2 else None
    if g[0] is None:
        return keyword_time(meta, keyword)
    return B.line_start(meta, g[0], keyword)


def render_section(cfg, k, force):
    sec = cfg.sections[k]
    dest = cfg.work / f"sec_{k:02d}.mp4"
    meta = json.loads((cfg.lang_dir / f"L{k}.json").read_text(encoding="utf-8"))
    dur = meta["duration"] + GAP
    if dest.exists() and not force:
        return dest, dur
    work = cfg.work / f"s{k:02d}"
    work.mkdir(parents=True, exist_ok=True)
    clips = [norm_clip(cfg, c) for c in sec["clips"]]
    listing, total, i = work / "bg.txt", 0.0, 0
    with open(listing, "w") as f:
        while total < dur + 1:
            c = clips[i % len(clips)]
            f.write(f"file '{c}'\n")
            total += min(16.0, B.duration(c))
            i += 1
    inputs = ["-f", "concat", "-safe", "0", "-i", listing, "-i", cfg.lang_dir / f"L{k}.wav"]
    dim = f",drawbox=x=0:y=0:w={W}:h={H}:color=black@{cfg.dim:.2f}:t=fill" if cfg.dim else ""
    chain = [f"[0:v]trim=duration={dur:.3f},setpts=PTS-STARTPTS,fps={FPS}{dim}[bg]"]
    last, idx = "bg", 2

    def add(png, x, y, fade_in=None, fade_out=None):
        nonlocal last, idx
        inputs.extend(["-loop", "1", "-i", png])
        f = "format=rgba"
        if fade_in is not None:
            f += f",fade=in:st={fade_in:.2f}:d=0.3:alpha=1"
        if fade_out is not None:
            f += f",fade=out:st={fade_out:.2f}:d=0.3:alpha=1"
        chain.append(f"[{idx}:v]{f}[o{idx}]")
        chain.append(f"[{last}][o{idx}]overlay={x}:{y}[v{idx}]")
        last, idx = f"v{idx}", idx + 1

    for png, x, y, fi, fo in (cfg.overlays_for(sec, work, meta) if cfg.overlays_for else []):
        add(png, x, y, fade_in=fi, fade_out=fo)
    if sec.get("card"):
        card_png(sec["card"][0], sec["card"][1], work / "card.png")
        add(work / "card.png", 0, 0, fade_in=0.15, fade_out=2.0)

    starts = [group_time(meta, g) for g in sec["groups"]]
    if cfg.text_after_card and sec.get("card"):
        starts = [max(s, CARD_TEXT_WAIT) for s in starts]
    for n, (g, start) in enumerate(zip(sec["groups"], starts)):
        end = starts[n + 1] if n + 1 < len(starts) else None
        if not g[1]:  # an empty group only ends the previous one (no plate is drawn)
            continue
        png = work / f"g{n}.png"
        group_png(g[1], png)
        add(png, TEXT_XY[0], TEXT_XY[1], fade_in=start, fade_out=(end - 0.25) if end else None)
    add(cfg.work / "footer.png", 0, FOOTER_Y)

    panel = cfg.panel_for(sec, meta) if cfg.panel_for else None
    if panel:
        inputs.extend(["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{PANEL_SIZE[0]}x{PANEL_SIZE[1]}", "-r", str(FPS), "-i", "-"])
        chain.append(f"[{idx}:v]format=rgba[chart]")
        chain.append(f"[{last}][chart]overlay={PANEL_XY[0]}:{PANEL_XY[1]}[vc]")
        last = "vc"
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "1:a",
           "-af", f"apad=pad_dur={GAP}", "-t", f"{dur:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", str(dest)]
    cmd = [str(c) for c in cmd]
    if panel:
        frames_fn, delay = panel
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            delayed(frames_fn, delay)(proc.stdin, dur)
        except BrokenPipeError:
            pass
        proc.stdin.close()
        if proc.wait():
            raise SystemExit(f"ffmpeg failed for section {k}")
    else:
        subprocess.run(cmd, check=True)
    return dest, dur


def video(cfg, only, force):
    cfg.work.mkdir(parents=True, exist_ok=True)
    footer_png(cfg.footer, cfg.work / "footer.png")
    secs = check_sections(cfg)
    parts, starts, t = [], [], 0.0
    for k in range(len(cfg.sections)):
        if only is not None and k != only:
            continue
        path, _ = render_section(cfg, k, force)
        parts.append(path)
        starts.append((t, secs[k][1]))
        t += B.duration(path)
        print(f"  section {k} {secs[k][1]}  {B.duration(path):.1f}s", flush=True)
    if only is not None:
        return
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    listing = cfg.work / "concat.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in parts))
    joined = cfg.work / "joined.mp4"
    B.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", 0, "-i", listing, "-c", "copy", joined])
    final = cfg.out_dir / cfg.final_name
    B.run(["ffmpeg", "-v", "error", "-y", "-i", joined, "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=9",
           "-c:a", "aac", "-b:a", "160k", "-ar", 44100, final])
    print(f"\n{final}  {B.duration(final) / 60:.1f} min\nChapters:")
    for s, title in starts:
        print(f"{int(s // 60)}:{int(s % 60):02d} {title}")


def main(cfg):
    ap = argparse.ArgumentParser(description=f"Longform renderer: {cfg.name}")
    ap.add_argument("mode", choices=["audio", "video"])
    ap.add_argument("sections", nargs="*", type=int)
    ap.add_argument("--only", type=int)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if args.mode == "audio":
        audio(cfg, args.sections or range(len(cfg.sections)))
    else:
        video(cfg, args.only, args.force)
