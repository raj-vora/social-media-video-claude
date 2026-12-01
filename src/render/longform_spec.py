"""Build a 16:9 long form from JSON specs instead of a per-video Python file, then render it with longform_video.py.

A series has one settings file (e.g. gold-2026/data/longform/gold.json):
  series  paths (with {stem} and {lang}), footage folder, dim, text_after_card, panel_delay, videos (spec folder)
  labels  {key: {lang: text}} for chart labels, titles and names
and one spec per video, named after the script stem without its language (longform_04_gold_dip.json for
longform_04_gold_dip_hi.md ... _gu.md):
  sections  one entry per script section: card, clips, panel, optional groups
  or blocks + order {default: [...], <lang>: [...]} when a language puts the sections in its own order
  langs     the languages the video exists in (optional)
  overrides Series fields that differ from the series defaults (name, lang_dir, text_lang, footer, tempo ...)

Section entry:
  card    "big" (the small line is the section title) or ["big", "small"]
  clips   footage names under the footage folder, cycled in order
  panel   {"type": "bars", "rows": [[label, value], ...], "title", "fmt"}
          {"type": "pairs", "rows": [[label, a, b], ...], "title", "names": [a_name, b_name], "fmt"}
  groups  [[sentence_index, [lines]], ...] to type the on-screen text here; otherwise it comes from the script's
          **On-screen text:** lines (longform_video.groups_from_script)
A label written as "{key}" becomes labels[key][lang]; "{key:arg}" also fills the label's {} with arg.
Speaker, tempo, text path and footer default to src/config/languages.json.

  .venv-tts/bin/python src/render/longform_spec.py SERIES_JSON STEM audio|video [--only k] [--force]
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = next(p for p in HERE.parents if (p / "src").is_dir())
sys.path[:0] = [str(HERE), str(REPO / "src" / "voice")]
import languages as LG  # noqa: E402
import longform_video as LV  # noqa: E402

LABEL_RE = re.compile(r"^\{(\w+)(?::(.+))?\}$")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def label(text, labels, lang):
    """"{key}" -> labels[key][lang], "{key:arg}" -> labels[key][lang].format(arg); anything else unchanged."""
    m = LABEL_RE.match(text) if isinstance(text, str) else None
    if not m or m.group(1) not in labels:
        return text
    out = labels[m.group(1)][lang]
    return out.format(m.group(2)) if m.group(2) is not None else out


def panel_tuple(p, labels, lang):
    """A JSON panel as the tuple longform_video's frame functions take."""
    lab = lambda x: label(x, labels, lang)  # noqa: E731
    if p["type"] == "bars":
        return ("bars", [(lab(r[0]), r[1]) for r in p["rows"]], lab(p["title"]), p["fmt"])
    if p["type"] == "pairs":
        return ("pairs", [(lab(r[0]), r[1], r[2]) for r in p["rows"]], lab(p["title"]),
                tuple(lab(n) for n in p["names"]), p["fmt"])
    raise ValueError(f"unknown panel type {p['type']!r}")


def video_sections(spec, lang):
    if "sections" in spec:
        return spec["sections"]
    order = spec["order"].get(lang, spec["order"]["default"])
    return [spec["blocks"][k] for k in order]


def panel_for(delay):
    def fn(sec, meta=None):
        """(frames_fn, delay): the chart appears later when the section opens with a chapter card."""
        p = sec.get("panel")
        if not p:
            return None
        frames = LV.bars_frames(p[1], p[2], p[3]) if p[0] == "bars" else LV.pairs_frames(p[1], p[2], p[3], p[4])
        return frames, delay["with_card"] if sec.get("card") else delay["without_card"]
    return fn


def build(series_path, stem):
    """The LV.Series for one script stem (e.g. longform_04_gold_dip_hi)."""
    cfg = load(series_path)
    s, labels = cfg["series"], cfg.get("labels", {})
    base, lang = stem.rsplit("_", 1)
    spec = load(REPO / s["videos"] / f"{base}.json")
    if lang not in spec.get("langs", LG.CODES):
        raise SystemExit(f"{base} has no {lang} version (langs: {spec['langs']})")
    ov = spec.get("overrides", {})
    path = lambda key: REPO / ov.get(key, s[key]).format(stem=stem, lang=lang)  # noqa: E731
    script = path("script")
    secs = LV.read_sections(script)
    entries = video_sections(spec, lang)
    from_script = None if all("groups" in e for e in entries) else LV.groups_from_script(script, ov.get("text_lang", LG.text_lang(lang)))
    assert len(entries) == len(secs), f"{script.name}: {len(secs)} script sections, spec has {len(entries)}"
    sections = []
    for k, ((_, title, _), e) in enumerate(zip(secs, entries)):
        card = e.get("card")
        card = (card, title) if isinstance(card, str) else tuple(card) if card else None
        groups = [tuple(g) for g in e["groups"]] if "groups" in e else from_script[k]
        panel = panel_tuple(e["panel"], labels, lang) if e.get("panel") else None
        sections.append(dict(title=title, card=card, clips=e["clips"], groups=groups, panel=panel))
    return LV.Series(
        name=ov.get("name", stem), script=script, sections=sections,
        lang_dir=path("lang_dir"), work=path("work"), out_dir=path("out_dir"), final_name=f"{stem}.mp4",
        voice_params=LG.voice_params(lang, ov.get("speaker")), text_lang=ov.get("text_lang", LG.text_lang(lang)),
        tempo=ov.get("tempo", LG.tempo(lang)), footage=path("footage"), dim=ov.get("dim", s["dim"]),
        text_after_card=ov.get("text_after_card", s["text_after_card"]), footer=ov.get("footer", LG.footer(lang)),
        panel_for=panel_for(s["panel_delay"]))


def main(series_path=None):
    """CLI: [SERIES_JSON] STEM audio|video ... (SERIES_JSON is given by a series wrapper)."""
    if series_path is None:
        series_path = sys.argv.pop(1)
    stem = sys.argv.pop(1)
    LV.main(build(series_path, stem))


if __name__ == "__main__":
    main()
