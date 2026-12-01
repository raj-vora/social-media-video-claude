"""Render missing Parler sentence takes into the shared cache (.cache/parler_sentences), on the CPU or the GPU.

One worker loop for every series: longform_voice.py (any script) and the series take planners
(exdiv-nov-2026/tools/take_worker.py: ex-dividend shorts, deep dives, the recap long form) build a job list with
plan_jobs() and hand it to run().

cpu: the pipeline's own Parler (fp32, tts_engines._parler()).
gpu: text encoder on the CPU (fp32, one thread), decoder + audio codec on CUDA (fp16). The 2 GB MX130 cannot hold the
     whole model and has no bf16; the codec must stay on the decoder's device. DAC_ON_CPU=1 decodes the audio codes on
     the CPU instead (long takes).
Each take is claimed with a .lock file holding the worker's PID (so a watchdog can clear a dead worker's locks) and
written atomically. Log lines: one per take (seconds to render, seconds of audio, real-time factor), then
"[mode] done: ..." only when no missing take is left for this worker. Reaching --limit exits with code 3 instead,
so a runner loop restarts the worker (a CPU process grows to ~9 GB).
"""
import os
import sys
import time


def plan_jobs(items, max_chars=None):
    """items: iterable of (sentences, params). Returns [(sentence, description, seed, cache path)] in order,
    without duplicates or fixed takes, skipping sentences longer than max_chars."""
    import tts_engines as T
    from timing import FIXED_TAKES
    jobs, seen = [], set()
    for sentences, params in items:
        for s, desc, seed, path in T.parler_plan(sentences, params):
            if s in FIXED_TAKES or path in seen or (max_chars and len(s) > max_chars):
                continue
            seen.add(path)
            jobs.append((s, desc, seed, path))
    return jobs


def prepare(mode):
    """Call before importing torch in GPU mode: keeps the pipeline's own loader on the CPU."""
    if mode == "gpu":
        os.environ["TTS_DEVICE"] = "cpu"
        os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"


class _Model:
    def __init__(self, mode):
        self.mode = mode
        self.model = None

    def load(self):
        import torch
        import tts_engines as T
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer
        if self.mode == "cpu":
            self.model, self.tok, self.desc_tok, _ = T._parler()
            return
        torch.set_num_threads(1)  # leave the cores to the CPU worker
        model = ParlerTTSForConditionalGeneration.from_pretrained(
            "ai4bharat/indic-parler-tts", torch_dtype=torch.float16, low_cpu_mem_usage=True, attn_implementation="eager")
        self.te = model.text_encoder.float()  # stays on CPU in fp32
        model.text_encoder = None
        for n, m in model.named_children():
            if n != "text_encoder" and m is not None:
                m.to("cuda")
        model.audio_encoder.float()
        if os.environ.get("DAC_ON_CPU"):  # long takes: only the decoder sits on the GPU
            model.audio_encoder.to("cpu")
            dec = model.audio_encoder.decode

            def decode(audio_codes, *a, **k):
                k = {kk: (vv.cpu() if hasattr(vv, "cpu") else vv) for kk, vv in k.items()}
                return dec(audio_codes.cpu(), *[x.cpu() if hasattr(x, "cpu") else x for x in a], **k)
            model.audio_encoder.decode = decode
        self.model = model
        self.tok = AutoTokenizer.from_pretrained("ai4bharat/indic-parler-tts")
        self.desc_tok = AutoTokenizer.from_pretrained(self.te.config._name_or_path or "google/flan-t5-large")

    def render(self, sentence, desc, seed):
        import torch
        d = self.desc_tok(desc, return_tensors="pt")
        p = self.tok(sentence, return_tensors="pt")
        torch.manual_seed(seed)
        if self.mode == "cpu":
            gen = self.model.generate(input_ids=d.input_ids, attention_mask=d.attention_mask,
                                      prompt_input_ids=p.input_ids, prompt_attention_mask=p.attention_mask)
        else:
            from transformers.modeling_outputs import BaseModelOutput
            with torch.no_grad():
                h = self.te(input_ids=d.input_ids, attention_mask=d.attention_mask).last_hidden_state
            gen = self.model.generate(encoder_outputs=BaseModelOutput(last_hidden_state=h.to("cuda", torch.float16)),
                                      attention_mask=d.attention_mask.cuda(),
                                      prompt_input_ids=p.input_ids.cuda(), prompt_attention_mask=p.attention_mask.cuda())
        return gen.to(torch.float32).cpu().numpy().squeeze(), self.model.config.sampling_rate


def run(mode, jobs, limit=None, reverse=False):
    """Render every missing take in jobs. mode: cpu|gpu. Exits with code 3 after `limit` takes."""
    prepare(mode)
    import soundfile as sf
    import torch
    if reverse:
        jobs = list(reversed(jobs))
    print(f"[{mode}] {len(jobs)} takes in plan, {sum(not j[3].exists() for j in jobs)} missing", flush=True)
    m = _Model(mode)
    done, t_all, a_all = 0, 0.0, 0.0
    for sentence, desc, seed, path in jobs:
        if limit is not None and done >= limit:
            _summary(mode, done, t_all, a_all)
            print(f"[{mode}] limit reached: {done} takes written, restarting", flush=True)
            sys.exit(3)
        if path.exists():
            continue
        lock = path.with_suffix(".lock")
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
        except FileExistsError:
            continue
        try:
            if m.model is None:
                t0 = time.time()
                m.load()
                print(f"[{mode}] model loaded in {time.time() - t0:.0f}s", flush=True)
            t0 = time.time()
            try:
                audio, rate = m.render(sentence, desc, seed)
            except torch.OutOfMemoryError:
                if mode == "gpu":
                    torch.cuda.empty_cache()
                print(f"[{mode}] OOM, left for the other worker: {sentence[:50]}", flush=True)
                continue
            if mode == "gpu":
                torch.cuda.empty_cache()
            dt, secs = time.time() - t0, len(audio) / rate
            if audio.size == 0 or not (abs(audio).max() > 1e-4) or not torch.isfinite(torch.tensor(audio)).all():
                print(f"[{mode}] BAD take (silent/NaN), skipped: {sentence[:50]}", flush=True)
                continue
            tmp = path.with_suffix(".tmp.wav")
            sf.write(str(tmp), audio, rate)
            os.replace(tmp, path)
            done += 1
            t_all += dt
            a_all += secs
            print(f"[{mode}] {dt:6.1f}s for {secs:4.1f}s audio (x{dt / secs:.1f})  {sentence[:60]}", flush=True)
        finally:
            if lock.exists():
                lock.unlink()
    _summary(mode, done, t_all, a_all)
    print(f"[{mode}] done: {done} takes written by this worker", flush=True)


def _summary(mode, done, t_all, a_all):
    if done:
        print(f"[{mode}] SUMMARY {done} takes, {t_all:.0f}s compute, {a_all:.0f}s audio, {t_all / done:.1f}s per take, "
              f"x{t_all / a_all:.2f} real-time", flush=True)
