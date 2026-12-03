"""Render the missing Parler takes of shorts and long forms into the shared sentence cache (.cache/parler_sentences).
Run a CPU worker and a GPU worker side by side (see CLAUDE.md); then the series renderer finds every take cached.

  take_worker.py cpu|gpu [--reverse] [--limit N] [--max-chars N] SHORT [SHORT ...]      ex-dividend shorts (make_exdiv.py)
  take_worker.py cpu|gpu ... --deep v1,v2,v3 --stocks JSON --stock CODE [--langs hi,mr,gu]   deep dives (deep_dive.py)
  take_worker.py cpu|gpu ... --deep v1 --topics JSON --stock CODE --langs hi,en             topic deep dives (e.g. gold)
  take_worker.py cpu|gpu ... --recap [--lang hi|mr|gu]                                  recap long form (make_recap_longform.py)
  take_worker.py cpu|gpu ... --script PATH [--lang hi|en|mr|gu] [--text-lang CODE]     any script in the ### / **VO:** format

This file only collects the sentences: each series module has a voice_items() that yields (sentences, Parler params),
and the worker loop itself (GPU split model, locks, atomic writes, --limit exit code 3) is src/voice/parler_worker.py.
For one long-form script, src/voice/run_longform_voice.sh does the same with its own watchdog.
"""
import argparse
import os
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "src").is_dir())
sys.path[:0] = [str(REPO / "src" / "voice"), str(REPO / "src" / "render"),
                str(REPO / "exdiv-nov-2026" / "tools"), str(REPO / "dividend-income-2026" / "tools")]
os.chdir(REPO)
import parler_worker as PW  # noqa: E402


def items(a):
    if a.recap:
        import make_recap_longform as RL
        RL.set_lang(a.lang or "hi")
        return RL.voice_items()
    if a.deep:
        import deep_dive as DD
        if a.topics:
            DD.set_topic(a.topics, a.stock)
            langs = a.langs or "hi"
        elif a.stocks:
            langs = a.langs or ",".join(DD.load_stocks(a.stocks)["langs"])
            DD.set_stock(a.stock)
        else:
            sys.exit("--deep needs --stocks JSON or --topics JSON")
        return DD.voice_items(a.deep.split(","), langs.split(","))
    if a.script:
        import languages as LG
        import script_format
        from timing import sentences_of
        lang = a.lang or "hi"
        params = LG.voice_params(lang)
        text_lang = a.text_lang or ("en" if lang == "en" else "hindi")
        return [(sentences_of(t, text_lang), params) for _, _, t in script_format.parse_sections(a.script)]
    import make_exdiv
    return make_exdiv.voice_items(a.shorts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["cpu", "gpu"])
    ap.add_argument("shorts", nargs="*", help="ex-dividend short ids (exdiv_scripts.SHORTS)")
    ap.add_argument("--reverse", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--max-chars", type=int)
    ap.add_argument("--deep", help="deep-dive variants, e.g. v1,v2,v3")
    ap.add_argument("--stock")
    ap.add_argument("--stocks", help="stocks JSON for --deep (e.g. dividend-income-2026/data/deep_dives/stocks.json)")
    ap.add_argument("--langs")
    ap.add_argument("--topics", help="topic-mode JSON for --deep (e.g. gold-2026/data/deep_dives/topics.json)")
    ap.add_argument("--recap", action="store_true")
    ap.add_argument("--lang")
    ap.add_argument("--script")
    ap.add_argument("--text-lang")
    a = ap.parse_args()
    PW.prepare(a.mode)  # before torch loads
    PW.run(a.mode, PW.plan_jobs(items(a), a.max_chars), limit=a.limit, reverse=a.reverse)


if __name__ == "__main__":
    main()
