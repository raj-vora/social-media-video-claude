"""Voice any longform script (### [m:ss–m:ss] sections with **VO:** lines) with Parler, using the shared sentence cache.

Works for any video series: pass the script, the Parler speaker and an output folder. Takes are cached per sentence in
.cache/parler_sentences, so workers can run side by side and a crash only loses the sentence in progress.

  worker cpu  [--reverse] [--limit N]           render missing takes on the CPU (fp32)
  worker gpu  [--reverse] [--max-chars 75]      render missing takes on the GPU (text encoder CPU fp32, decoder fp16)
  assemble                                      write S01.wav... per section + manifest.json from the cache

Common flags: --script PATH  --speaker NAME (Parler speaker, e.g. Aman hi, Raghav en, Sanjay mr, Yash gu)
              --lang hi|en|mr|gu (default hi)  --out DIR (default <script folder>/../assets/voiceover/<lang>/<script stem>)

Used by run_longform_voice.sh, which runs two CPU workers and one GPU worker with a stall watchdog (see README.md here).
Each worker prints "[mode] done: ..." only when no missing takes are left for it.
"""
import argparse
import json
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = next(p for p in HERE.parents if (p / "src").is_dir())
sys.path[:0] = [str(HERE)]
import languages as LG  # noqa: E402
import parler_worker as PW  # noqa: E402
import script_format  # noqa: E402


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["worker", "assemble"])
    ap.add_argument("device", nargs="?", choices=["cpu", "gpu"], help="worker only")
    ap.add_argument("--script", required=True)
    ap.add_argument("--speaker")
    ap.add_argument("--lang", default="hi", choices=sorted(LG.CODES))
    ap.add_argument("--out")
    ap.add_argument("--text-lang", help="text path: hindi (legacy, default for hi/mr/gu) or the script's own "
                                         "code (hi, mr, gu, en) for the independent per-language paths")
    ap.add_argument("--reverse", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--max-chars", type=int)
    a = ap.parse_args()
    a.script = Path(a.script).resolve()
    a.speaker = a.speaker or LG.speaker(a.lang)
    a.text_lang = a.text_lang or ("en" if a.lang == "en" else "hindi")
    if not a.out:
        a.out = a.script.parent.parent / "assets" / "voiceover" / a.lang / a.script.stem
    a.out = Path(a.out).resolve()
    return a


def plan(a):
    """Every (sentence, description, seed, cache path) the script needs, in script order, without duplicates."""
    from timing import sentences_of
    params = {"speaker": a.speaker}
    items = ((sentences_of(text, a.text_lang), params) for _, _, text in script_format.parse_sections(a.script))
    return PW.plan_jobs(items, a.max_chars)


def worker(a):
    PW.prepare(a.device)
    PW.run(a.device, plan(a), limit=a.limit, reverse=a.reverse)


def wav_seconds(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def assemble(a):
    """Write one wav per section from the cache (every take must already be there) and a manifest."""
    import tts_engines as T
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for i, (start, end, text) in enumerate(script_format.parse_sections(a.script), 1):
        dest = a.out / f"S{i:02d}.wav"
        from timing import sentences_of
        audio, rate = T.parler_sentences(sentences_of(text, a.text_lang), {"speaker": a.speaker})
        T._write_wav(dest, audio, rate)
        manifest[f"S{i:02d}"] = {"slot_start": start, "slot_end": end, "seconds": round(wav_seconds(dest), 2),
                                 "chars": len(text)}
        print(f"S{i:02d}: {manifest[f'S{i:02d}']['seconds']}s (slot {end - start}s)", flush=True)
    (a.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"ALL SECTIONS WRITTEN to {a.out}", flush=True)


if __name__ == "__main__":
    args = parse_args()
    if args.mode == "worker":
        if not args.device:
            sys.exit("worker needs cpu or gpu")
        worker(args)
    else:
        assemble(args)
