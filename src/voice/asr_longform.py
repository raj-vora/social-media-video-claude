"""Whisper-check every Parler take of a longform script (any series, any language) before assembling or publishing.

Flags takes that look garbled or clipped: low text similarity between what the script says and what Whisper
heard, or speech far shorter/longer than the sentence's length suggests (fp16 GPU takes can come out as noise,
and Parler can swallow long numbers).

  .venv-tts/bin/python src/voice/asr_longform.py --script PATH --lang hi|en|mr|gu [--text-lang CODE]
        [--speaker NAME] [--model medium] [--min-sim 0.6] [--all] [--json OUT]

Marathi and Gujarati are transcribed in Hindi mode too (Whisper's mr/gu modes often return nothing for good
takes). Gujarati is compared after mapping Whisper's Devanagari back to Gujarati script. Prints only flagged
takes unless --all. Re-roll a flagged take by deleting its cache wav (GPU-made) or changing a comma.
"""
import argparse
import difflib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = next(p for p in HERE.parents if (p / "src").is_dir())
sys.path[:0] = [str(HERE)]
os.environ.setdefault("HF_HOME", str(REPO / ".cache" / "huggingface"))
import script_format  # noqa: E402
import languages  # noqa: E402  (speaker per language: src/config/languages.json)

WHISPER_LANG = {"hi": ["hi"], "mr": ["hi"], "gu": ["hi"], "en": ["en"]}
CHARS_PER_SEC = {"hi": 14.9, "mr": 14.9, "gu": 12.3, "en": 16.0}  # speech only, measured on earlier takes


def norm(text):
    return re.sub(r"[^\w]+", "", text.lower())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--lang", required=True, choices=sorted(WHISPER_LANG))
    ap.add_argument("--text-lang")
    ap.add_argument("--speaker")
    ap.add_argument("--model", default="medium")
    ap.add_argument("--min-sim", type=float, default=0.6)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    text_lang = a.text_lang or ("en" if a.lang == "en" else "hindi")
    speaker = a.speaker or languages.speaker(a.lang)

    import numpy as np
    import soundfile as sf
    import tts_engines as T
    from faster_whisper import WhisperModel
    from timing import FIXED_TAKES, sentences_of

    asr = WhisperModel(a.model, device="cpu", compute_type="int8", cpu_threads=2)
    rows, flagged = [], 0
    for i, (_, _, text) in enumerate(script_format.parse_sections(Path(a.script)), 1):
        for s, _, _, path in T.parler_plan(sentences_of(text, text_lang), {"speaker": speaker}):
            path = FIXED_TAKES.get(s, path)
            if not Path(path).exists():
                rows.append({"section": i, "said": s, "take": Path(path).name, "missing": True})
                flagged += 1
                print(f"S{i:02d} MISSING  {s}", flush=True)
                continue
            audio, rate = sf.read(str(path), dtype="float32")
            a16 = np.interp(np.arange(0, len(audio), rate / 16000), np.arange(len(audio)), audio).astype(np.float32)
            heard = ""
            for wl in WHISPER_LANG[a.lang]:
                segs = asr.transcribe(a16, language=wl, beam_size=5, condition_on_previous_text=False)[0]
                heard = " ".join(z.text.strip() for z in segs)
            # Whisper writes numbers as digits; spell them like the script before comparing
            cmp = T.numbers_to_words(heard, "english" if a.lang == "en" else "hindi")
            if text_lang in T.NEW_LANGS:  # Whisper writes ETF, SBI... in Latin: spell them like the script does
                cmp = T._ACRONYM_RE.sub(lambda m: T.ACRONYMS_DEVA[m.group(0)], cmp)
            cmp = T.to_gujarati(cmp) if a.lang == "gu" else cmp
            sim = difflib.SequenceMatcher(None, norm(s), norm(cmp)).ratio()
            secs = len(audio) / rate
            expect = len(s) / CHARS_PER_SEC[a.lang]
            # duration only for longer sentences: a short one ("हाँ।") carries fixed lead-in/out silence
            bad = sim < a.min_sim or (len(s) > 20 and not (0.5 * expect <= secs <= 2.0 * expect))
            flagged += bad
            rows.append({"section": i, "said": s, "heard": heard, "sim": round(sim, 2), "seconds": round(secs, 1),
                         "expected": round(expect, 1), "take": Path(path).name, "flag": bool(bad)})
            if bad or a.all:
                print(f"S{i:02d} {'FLAG' if bad else 'ok  '} sim {sim:.2f} {secs:4.1f}s (~{expect:.1f}s) {Path(path).name}"
                      f"\n   said:  {s}\n   heard: {heard}", flush=True)
    print(f"{len(rows)} takes checked, {flagged} flagged", flush=True)
    if a.json:
        Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
