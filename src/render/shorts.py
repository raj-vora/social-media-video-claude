"""9:16 short building blocks shared by every series: footage clips, on-screen text, banner and footer strips, and
one rendered segment (footage + banner + timed text lines + optional chart over the voiceover).

  import shorts as B      # also re-exports the common.py names (font, colours, run, duration, wrap, line_start ...)
  B.norm_clip("savings/savings_01", 16)          cropped 1080x1920 clip from the footage pool (cached)
  B.text_png(text, png, size, colour)            one wrapped on-screen line; returns its height
  B.banner_png(rank, name, yield_pct, png)       "#N  NAME  x% YIELD" strip
  B.footer_png(png[, text])                      disclaimer strip (src/config/defaults.json)
  B.render_segment(dest, clip, wav, texts, banner, footer, series, ...)
Footage pool, clip cache and disclaimer: src/config/defaults.json.
"""
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (BOLD, REG, ACCENT, WHITE, DIM, GREEN, LEAD, run, duration, font, wrap,  # noqa: E402,F401 (re-exported)
                    chart_frames, line_start)
from defaults import CLIP_CACHE, DISCLAIMER, FOOTAGE, THUMB_BG  # noqa: E402,F401

W, H, FPS = 1080, 1920, 30
GAP = 0.25  # silence after each section


def text_png(text, dest, size, color, width=940):
    """One on-screen line (wrapped) as a transparent PNG with a dark outline."""
    fnt = font(size)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    lines = wrap(probe, text.replace(" -> ", " → "), fnt, width)
    h = int(len(lines) * size * 1.22) + 24
    img = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        d.text((W / 2, 12 + i * size * 1.22), ln, font=fnt, fill=color, anchor="ma", stroke_width=6, stroke_fill=(0, 0, 0, 255))
    img.save(dest)
    return h


def banner_png(rank, name, yld, dest):
    img = Image.new("RGBA", (W, 230), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((40, 30, W - 40, 190), 40, fill=(0, 0, 0, 170))
    d.text((80, 110), f"#{rank}", font=font(72), fill=ACCENT, anchor="lm")
    chip = f"{yld}% YIELD"
    d.text((W - 80, 110), chip, font=font(40), fill=GREEN, anchor="rm")
    x0 = 80 + d.textlength(f"#{rank}", font=font(72)) + 30
    room = W - 80 - d.textlength(chip, font=font(40)) - x0 - 25
    size = 56
    while d.textlength(name.upper(), font=font(size)) > room:  # long names (Hero MotoCorp) shrink to fit
        size -= 2
    d.text((x0, 110), name.upper(), font=font(size), fill=WHITE, anchor="lm")
    img.save(dest)


def footer_png(dest, text=DISCLAIMER):
    """The disclaimer strip at the bottom of a short."""
    img = Image.new("RGBA", (W, 100), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((90, 14, W - 90, 86), 30, fill=(0, 0, 0, 150))
    d.text((W / 2, 50), text, font=font(30, False), fill=(240, 240, 240, 255), anchor="mm")
    img.save(dest)


def norm_clip(name, seconds):
    """Footage cropped to 1080x1920, 30 fps, no audio, cached."""
    dest = CLIP_CACHE / f"{name.replace('/', '_')}.mp4"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-v", "error", "-y", "-i", FOOTAGE / f"{name}.mp4", "-t", 16, "-an",
             "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},eq=brightness=-0.12:saturation=1.1",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", 22, "-pix_fmt", "yuv420p", dest])
    return dest


def render_segment(dest, clip, audio, texts, banner, footer, series, shade=0.0, chart_title=None, shade_h=640):
    """One section: footage + banner + staggered text lines (+ chart) over the voiceover."""
    dur = duration(audio) + GAP
    inputs = ["-stream_loop", "-1", "-i", clip, "-i", audio, "-i", banner, "-i", footer]
    chain = [f"[0:v]trim=duration={dur:.3f},setpts=PTS-STARTPTS[bg]", (f"[bg]drawbox=x=0:y=330:w=1080:h={shade_h}:color=black@{shade}:t=fill:enable='gte(t,{texts[0][2] - 0.1:.2f})'[bg2];[bg2]" if shade and texts else "[bg]") + "[2:v]overlay=0:90[v1]", "[v1][3:v]overlay=0:1640[v2]"]
    last, idx, y = "v2", 4, 380
    for k, (png, h, start) in enumerate(texts):
        inputs += ["-loop", "1", "-i", png]
        chain.append(f"[{idx}:v]format=rgba,fade=in:st={start:.2f}:d=0.35:alpha=1[t{k}]")
        chain.append(f"[{last}][t{k}]overlay=0:{y}:enable='gte(t,{start:.2f})'[o{k}]")
        last, idx, y = f"o{k}", idx + 1, y + h + 10
    proc = None
    if series:
        inputs += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "1000x640", "-r", FPS, "-i", "-"]
        chain.append(f"[{idx}:v]fade=in:st=0.4:d=0.4:alpha=1[ch]")
        chain.append(f"[{last}][ch]overlay=40:990:enable='gte(t,0.4)'[oc]")
        last = "oc"
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "1:a",
           "-af", f"apad=pad_dur={GAP}", "-t", f"{dur:.3f}", "-r", FPS, "-c:v", "libx264", "-preset", "veryfast", "-crf", 23,
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", 44100, "-ac", 2, dest]
    cmd = [str(c) for c in cmd]
    if series:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            chart_frames(series, proc.stdin, dur, *([chart_title] if chart_title else []))
        except BrokenPipeError:
            pass
        proc.stdin.close()
        if proc.wait():
            raise SystemExit(f"ffmpeg failed for {dest}")
    else:
        subprocess.run(cmd, check=True)
