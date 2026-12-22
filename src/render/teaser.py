"""9:16 teaser cut from a finished 16:9 long form (longform_video.py layout), ending on a "full video" card and a
half-second cover frame. Reuses the long form's own voice and graphics, so only the closing line is newly voiced.

  .venv-tts/bin/python src/render/teaser.py SPEC.json [--langs hi,en] [--force]

SPEC (JSON, paths relative to the repo, "{lang}" filled in per language):
  longform  final long-form mp4               build  its build folder (sec_NN.mp4, to find chapter offsets)
  voice     its voice folder (L<k>.json)       script its script (on-screen groups, to know when the text plate changes)
  section   chapter index k to cut from         cta_voice  folder of the voiced closing line (S01.wav, longform_voice.py)
  out       output mp4                          cover_clip / end_clip  footage names for the cover and the end card
  langs: {code: {from, to (sentence indexes, inclusive), cta_start (optional, seconds into S01.wav), head: [number line, subline], cta: [line1, line2, sub],
                 cover: [big, line, pill]}}

Layout: the teaser's own number headline on top, the long form's text plate and chart panel cropped and stacked
below, the language footer at the bottom. While the chapter card is up (first CARD_TEXT_WAIT s) the card is shown
instead. If the plate moves on to the next text group inside the cut, its last frame is held so the text keeps
matching the voice.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO / "src" / "voice")]
import common as C  # noqa: E402
import languages as LG  # noqa: E402
import longform_video as LV  # noqa: E402
import script_format  # noqa: E402
import thumbnails as T  # noqa: E402

W, H, FPS = 1080, 1920, 30
YELLOW, WHITE, GREEN = T.ACCENT, T.WHITE, T.GREEN
# crops of the 1920x1080 long-form frame (longform_video.py: TEXT_XY, PANEL_XY, PANEL_SIZE)
PLATE = (860, 530, LV.TEXT_XY[0] - 30, LV.TEXT_XY[1] - 15)
CHART = (1020, 430, LV.PANEL_XY[0] - 10, LV.PANEL_XY[1] - 10)
CARD = (1280, 480, 320, 300)
PLATE_Y, CHART_Y, CARD_Y = 430, 1130, 760
COVER_SECONDS, END_PAD = 0.5, 0.6
# burned-in captions (filmcraft-cli): one short line just above the footer, below the chart panel
CAPTION_FONTS = {"hi": "Noto Sans Devanagari", "mr": "Noto Sans Devanagari", "en": "Noto Sans"}
CAPTION_CHARS = {"en": 15}
CAPTION_MARGIN = 0.105


def fill(path, lang, key=None):
    return REPO / path.replace("{key}", key or lang).replace("{lang}", lang)


def png_header(lines, dest):
    im = Image.new("RGBA", (W, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    T.line_fit(d, (W // 2, 200), lines[0], 118, YELLOW, canvas_w=W)
    T.line_fit(d, (W // 2, 330), lines[1], 70, WHITE, stroke=8, canvas_w=W)
    im.save(dest)


def png_footer(text, dest):
    im = Image.new("RGBA", (W, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    size = T.fit(d, text, 30, W - 120, bold=False)
    f = C.font(size, bold=False)
    w = d.textlength(text, font=f)
    d.rounded_rectangle((W / 2 - w / 2 - 28, 30, W / 2 + w / 2 + 28, 90), 30, fill=(0, 0, 0, 170))
    d.text((W / 2, 60), text, font=f, fill=(230, 230, 230), anchor="mm")
    im.save(dest)


def png_end(clip, cta, footer, dest):
    im = T.frame(clip, W, H).convert("RGBA")
    d = ImageDraw.Draw(im)
    T.line_fit(d, (W // 2, 700), cta[0], 120, WHITE, canvas_w=W)
    T.line_fit(d, (W // 2, 850), cta[1], 120, YELLOW, canvas_w=W)
    T.pill_fit(d, W // 2, 1060, cta[2], 60, WHITE, canvas_w=W)
    # a play-button mark under the text
    cx, cy, r = W // 2, 1330, 110
    d.rounded_rectangle((cx - r * 1.4, cy - r, cx + r * 1.4, cy + r), 50, fill=(230, 40, 40, 255))
    d.polygon([(cx - 38, cy - 55), (cx - 38, cy + 55), (cx + 58, cy)], fill=WHITE)
    im.alpha_composite(Image.open(footer), (0, H - 230))
    im.convert("RGB").save(dest, quality=95)


def png_cover(clip, cover, dest):
    im = T.frame(clip, W, H).convert("RGBA")
    d = ImageDraw.Draw(im)
    T.line_fit(d, (W // 2, 720), cover[0], 220, YELLOW, stroke=14, canvas_w=W)
    T.line_fit(d, (W // 2, 930), cover[1], 104, WHITE, canvas_w=W)
    T.pill_fit(d, W // 2, 1130, cover[2], 66, GREEN, canvas_w=W)
    im.convert("RGB").save(dest, quality=95)


def section_offset(build, k):
    return sum(C.duration(build / f"sec_{i:02d}.mp4") for i in range(k))


def plate_switch(script, meta, k, text_lang):
    """Section-relative time the text plate moves to its second group, or None."""
    groups = LV.groups_from_script(script, text_lang)[k]
    return LV.group_time(meta, groups[1]) if len(groups) > 1 else None


def display_sentences(script, k, meta):
    """The script's written sentences (digits, Latin acronyms) for section k, matched to the voiced sentences;
    falls back to the spoken text when the split does not line up."""
    vo = script_format.parse_sections(script)[k][2]
    parts = [x for x in re.split(r"(?<=[।?!.])\s+", vo) if x.strip()]
    spoken = [x["text"] for x in meta["sentences"]]
    return parts if len(parts) == len(spoken) else spoken


def chunks(text, t0, t1, max_chars):
    """Split a sentence into short caption lines, timed by their share of its characters."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    def weight(x):  # rough spoken length: a digit or Latin capital takes longer to say than it takes to write
        return sum(4 if c.isdigit() else 2 if "A" <= c <= "Z" else 1 for c in x)
    total, t, out = sum(weight(x) for x in lines), t0, []
    for x in lines:
        d = (t1 - t0) * weight(x) / total
        out.append((t, t + d, x))
        t += d
    return out


def srt(cues, dest):
    def ts(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    dest.write_text("".join(f"{i}\n{ts(a)} --> {ts(b)}\n{x}\n\n" for i, (a, b, x) in enumerate(cues, 1)),
                    encoding="utf-8")


def burn_captions(src, srt_path, lang, dest, work):
    """Burn the SRT into src with filmcraft-cli (headless): a 1080x1920 sequence, a caption track, H.264 export."""
    fontname = CAPTION_FONTS.get(lang, "Noto Sans")
    lines = [
        {"id": "file.import", "params": {"paths": [str(src)]}},
        {"id": "file.newSequence", "params": {"name": "teaser", "width": W, "height": H, "fps": FPS,
                                              "sampleRate": 44100, "video": 1, "audio": 1}},
        {"id": "timeline.place", "params": {"item": 1, "track": "V1", "seconds": 0, "insert": False}},
        {"id": "captions.import", "params": {"path": str(srt_path), "language": lang}},
        {"id": "captions.setStyle", "params": {"track": "C1", "font": fontname, "fontStyle": "Bold", "size": 64,
                                               "color": "#ffffff", "background": True,
                                               "backgroundColor": "#000000c8", "anchor": "bottom",
                                               "margin": CAPTION_MARGIN}},
        {"id": "file.exportMedia", "params": {"path": str(dest), "format": "h264", "burnCaptions": True,
                                              "crf": 20, "range": "entire"}},
    ]
    script = work / "burn.jsonl"
    script.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8")
    C.run(["filmcraft-cli", "--compact", "run", script], stdout=subprocess.DEVNULL)


def render_cut(spec, lang, cut, work, n):
    """One cut of the long form, restacked to 9:16. Returns (mp4, duration, caption cues relative to the cut)."""
    k = cut["section"]
    meta = json.loads((fill(spec["voice"], lang) / f"L{k}.json").read_text(encoding="utf-8"))
    sents = meta["sentences"]
    a, b = max(0.0, sents[cut["from"]]["start"] - 0.05), sents[cut["to"]]["end"] + 0.25
    longform = fill(spec["longform"], lang)
    t0 = section_offset(fill(spec["build"], lang), k) + a
    dur = b - a
    card_end = max(0.0, LV.CARD_TEXT_WAIT - a) if cut.get("card", True) else 0.0  # chapters without a card
    script = fill(spec["script"], lang)
    sw = plate_switch(script, meta, k, LG.text_lang(lang))
    hold = (sw - a) if sw is not None and a < sw < b else None
    shown = display_sentences(script, k, meta)
    cues = [(sents[i]["start"] - a, sents[i]["end"] - a, shown[i]) for i in range(cut["from"], cut["to"] + 1)]

    pw, ph, px, py = PLATE
    cw, ch, cx, cy = CHART
    kw, kh, kx, ky = CARD
    inputs = ["-ss", f"{t0:.3f}", "-t", f"{dur:.3f}", "-i", longform,
              "-loop", "1", "-i", work / "head.png", "-loop", "1", "-i", work / "foot.png"]
    chain = [
        "[0:v]split=4[s0][s1][s2][s3]",
        f"[s0]scale=-2:{H},crop={W}:{H},boxblur=24:2,eq=brightness=-0.22[bg]",
        f"[s1]crop={kw}:{kh}:{kx}:{ky},scale={W}:-2[card]",
        f"[s2]crop={pw}:{ph}:{px}:{py},scale={W}:-2[plate]",
        f"[s3]crop={cw}:{ch}:{cx}:{cy},scale={W}:-2[chart]",
        f"[bg][card]overlay=0:{CARD_Y}:enable='lt(t,{card_end:.2f})'[v1]",
        f"[v1][chart]overlay=0:{CHART_Y}:enable='gte(t,{card_end:.2f})'[v2]",
    ]
    if hold is not None:
        still = work / f"plate_hold_{n}.png"
        C.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0 + hold - 0.4:.3f}", "-i", longform, "-frames:v", 1,
               "-vf", f"crop={pw}:{ph}:{px}:{py},scale={W}:-2", still])
        inputs += ["-loop", "1", "-i", still]
        chain += [f"[v2][plate]overlay=0:{PLATE_Y}:enable='between(t,{card_end:.2f},{hold:.2f})'[v3]",
                  f"[v3][3:v]overlay=0:{PLATE_Y}:enable='gt(t,{hold:.2f})'[v4]"]
    else:
        chain.append(f"[v2][plate]overlay=0:{PLATE_Y}:enable='gte(t,{card_end:.2f})'[v4]")
    chain += ["[v4][1:v]overlay=0:0[v5]", f"[v5][2:v]overlay=0:{H - 200},fps={FPS},format=yuv420p[v]"]
    body = work / f"body_{n}.mp4"
    C.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", "[v]", "-map", "0:a",
           "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
           "-ar", 44100, "-ac", 2, body])
    print(f"  cut {n}: section {k}, {t0:.2f}-{t0 + dur:.2f}s of {longform.name}")
    return body, C.duration(body), cues


def png_bars(bg_clip, head, rows, title, foot, dest):
    """A full 9:16 frame: blurred footage, the teaser headline, and a horizontal bar chart of (label, value, text,
    colour) rows, longest bar = largest value."""
    im = T.frame(bg_clip, W, H).convert("RGBA")
    im.alpha_composite(Image.open(head), (0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1 = 70, 470, W - 70
    d.rounded_rectangle((x0 - 20, y0 - 30, x1 + 20, y0 + 150 + 250 * len(rows)), 36, fill=(14, 18, 28, 225))
    d.text((x0 + 10, y0 + 40), title, font=C.font(50), fill=WHITE, anchor="lm")
    top, scale = max(r[1] for r in rows), (x1 - x0 - 20)
    for i, (label, value, text, color) in enumerate(rows):
        y = y0 + 160 + 250 * i
        d.text((x0 + 10, y), label, font=C.font(52), fill=(225, 225, 225), anchor="lm")
        w = int(scale * value / top)
        d.rounded_rectangle((x0 + 10, y + 50, x0 + 10 + w, y + 130), 18, fill=tuple(color))
        d.text((x0 + 30, y + 90), text, font=C.font(56), fill=(15, 15, 15), anchor="lm")
    im.alpha_composite(Image.open(foot), (0, H - 200))
    im.convert("RGB").save(dest, quality=95)


def render_panel(spec, lang, panel, cfg, work, n):
    """A newly voiced segment over a bar-chart frame (e.g. the same money in an FD). Returns (mp4, duration, cues)."""
    voice = fill(panel["voice"], lang)
    wav = voice / "S01.wav"
    png = work / f"panel_{n}.jpg"
    png_bars(panel["clip"], work / "head.png", cfg["rows"], cfg["title"], work / "foot.png", png)
    dur = C.duration(wav) + 0.3
    dest = work / f"body_{n}.mp4"
    C.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", png, "-i", wav, "-filter_complex",
           f"[0:v]fps={FPS},format=yuv420p,fade=in:st=0:d=0.2[v];[1:a]apad,aformat=sample_rates=44100:channel_layouts=stereo[a]",
           "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k", "-ar", 44100, "-ac", 2, dest])
    # captions: the script's sentences, spread over the take by their written length
    vo = script_format.parse_sections(fill(panel["script"], lang))[0][2]
    sents = [x for x in re.split(r"(?<=[।?!.])\s+", vo) if x.strip()]
    total, t, cues = sum(len(x) for x in sents), 0.1, []
    span = dur - 0.4
    for x in sents:
        d = span * len(x) / total
        cues.append((t, t + d, x))
        t += d
    print(f"  cut {n}: panel {wav.parent.name}")
    return dest, C.duration(dest), cues


def build(spec, key, force):
    cfg = spec["langs"][key]
    lang = cfg.get("lang", key)
    out = fill(spec["out"], lang, key)
    if out.exists() and not force:
        print(f"{out} exists (--force to rebuild)")
        return out
    work = REPO / ".cache" / "teasers" / out.stem
    work.mkdir(parents=True, exist_ok=True)
    png_header(cfg["head"], work / "head.png")
    png_footer(LG.footer(lang), work / "foot.png")
    png_end(spec["end_clip"], cfg["cta"], work / "foot.png", work / "end.jpg")
    png_cover(spec["cover_clip"], cfg["cover"], work / "cover.jpg")

    cuts = cfg.get("cuts") or [{"section": spec["section"], "from": cfg["from"], "to": cfg["to"]}]
    parts, cues, t = [], [], 0.0
    for n, cut in enumerate(cuts):
        if "panel" in cut:
            body, d, cc = render_panel(spec, lang, spec["panels"][cut["panel"]], cfg[cut["panel"]], work, n)
        else:
            body, d, cc = render_cut(spec, lang, cut, work, n)
        parts.append(body)
        cues += [(t + x, t + y, s) for x, y, s in cc]
        t += d

    # end card with the voiced closing line, then the cover frame (silent)
    cta_dir = fill(spec["cta_voice"], lang)
    cta_wav = cta_dir / "S01.wav"
    cta_start = cfg.get("cta_start", 0.0)  # skip the closing line's first sentence to keep the teaser near 40 s
    cta_len = C.duration(cta_wav) - cta_start
    end_dur = cta_len + END_PAD
    end = work / "end.mp4"
    C.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", work / "end.jpg", "-ss", f"{cta_start:.2f}", "-i", cta_wav,
           "-filter_complex", f"[0:v]fps={FPS},format=yuv420p,fade=in:st=0:d=0.25[v];[1:a]apad,aformat=sample_rates=44100:channel_layouts=stereo[a]",
           "-map", "[v]", "-map", "[a]", "-t", f"{end_dur:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k", "-ar", 44100, "-ac", 2, end])
    cta_text = cfg.get("cta_caption")
    if cta_text:
        cues.append((t + 0.1, t + 0.1 + cta_len, cta_text))
    cover = work / "cover.mp4"
    C.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", work / "cover.jpg", "-f", "lavfi", "-i",
           "anullsrc=r=44100:cl=stereo", "-t", COVER_SECONDS, "-vf", f"fps={FPS},format=yuv420p",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-shortest", cover])

    out.parent.mkdir(parents=True, exist_ok=True)
    seq = parts + [end, cover]
    inputs = [x for p in seq for x in ("-i", p)]
    streams = "".join(f"[{i}:v][{i}:a]" for i in range(len(seq)))
    joined = work / "joined.mp4" if cfg.get("captions") else out
    C.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex",
           f"{streams}concat=n={len(seq)}:v=1:a=1[v][a0];[a0]loudnorm=I=-16:TP=-1.5:LRA=9[a]",
           "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac",
           "-b:a", "160k", "-ar", 44100, "-movflags", "+faststart", joined])
    if cfg.get("captions"):
        max_chars = CAPTION_CHARS.get(lang, 18)
        lines = [c for a, b, x in cues for c in chunks(x, a, b, max_chars)]
        srt(lines, work / "captions.srt")
        burned = work / "burned.mp4"
        burn_captions(joined, work / "captions.srt", lang, burned, work)
        # filmcraft's export, with faststart for posting
        C.run(["ffmpeg", "-v", "error", "-y", "-i", burned, "-c", "copy", "-movflags", "+faststart", out])
    print(f"{out}  {C.duration(out):.1f}s")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--langs")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    for lang in (a.langs.split(",") if a.langs else spec["langs"]):
        build(spec, lang, a.force)


if __name__ == "__main__":
    main()
