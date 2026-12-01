#!/usr/bin/env bash
# Voice any longform script: two CPU workers plus one GPU worker sharing .cache/parler_sentences, then assemble.
#
#   bash src/voice/run_longform_voice.sh SCRIPT [SPEAKER] [LANG] [OUT_DIR] [TEXT_LANG]
#   TEXT_LANG: the voice text path, "hindi" (legacy, default for hi/mr/gu) or the script's own code (hi, mr, gu, en)
#   for the independent per-language paths. New scripts pass their own code, e.g.
#   bash src/voice/run_longform_voice.sh gold-2026/scripts/longform_04_gold_dip_mr.md Sanjay mr "" mr
#   e.g. bash src/voice/run_longform_voice.sh gold-2026/scripts/longform_02_sgb_hi.md Aman hi
#
# CPU workers restart if they exit without printing "done" (out-of-memory on long sentences), and every
# CPU_LIMIT takes (default 12) to free memory. CPU_WORKERS=1 runs one CPU worker instead of two.
# The GPU worker takes the shorter sentences (--max-chars 75, reverse order). It is restarted when its log has
# no new line for 60 s after the model has loaded (a stall), and its locks are cleared on each restart.
# Logs go to <OUT_DIR>/logs/. To stop a run, kill the PIDs printed at start (never pkill -f on a pattern in your own command).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PY="$ROOT/.venv-tts/bin/python"
SCRIPT="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
LANG_CODE="${3:-hi}"
SPEAKER="${2:-$("$PY" "$HERE/languages.py" speaker "$LANG_CODE")}"  # default: src/config/languages.json
OUT="${4:-}"; OUT="${OUT:-$(dirname "$SCRIPT")/../assets/voiceover/$LANG_CODE/$(basename "$SCRIPT" .md)}"
OUT="$(mkdir -p "$OUT" && cd "$OUT" && pwd)"
LOGDIR="$OUT/logs"
CACHE="$ROOT/.cache/parler_sentences"
mkdir -p "$LOGDIR"
cd "$ROOT" || exit 1
W="$HERE/longform_voice.py"
COMMON=(--script "$SCRIPT" --speaker "$SPEAKER" --lang "$LANG_CODE" --out "$OUT")
[ -n "${5:-}" ] && COMMON+=(--text-lang "$5")

cpu_worker() {  # $1 = worker name
  local name=$1 n=0
  while :; do
    # --limit: restart every CPU_LIMIT takes, since a CPU process grows to ~9 GB and stalls the box.
    # Memory watchdog: long sentences grow it faster (a Marathi run swapped for 3 hours on 28 Nov 2026), so the
    # worker is also restarted when its RSS passes CPU_MAX_MB (default 6500; only the take in progress is lost).
    "$PY" "$W" worker cpu --limit "${CPU_LIMIT:-12}" "${COMMON[@]}" >> "$LOGDIR/$name.log" 2>&1 &
    local wpid=$! rss
    while kill -0 "$wpid" 2>/dev/null; do
      sleep 10
      rss=$(ps -o rss= -p "$wpid" 2>/dev/null | tr -d ' ')
      if [ -n "$rss" ] && [ "$rss" -gt $(( ${CPU_MAX_MB:-6500} * 1024 )) ]; then
        echo "[$name] memory watchdog: ${rss} kB, restarting" >> "$LOGDIR/$name.log"
        kill "$wpid" 2>/dev/null
      fi
    done
    wait "$wpid" 2>/dev/null
    "$PY" - "$CACHE" "$wpid" <<'PYEOF'
import sys, pathlib
cache, pid = pathlib.Path(sys.argv[1]), sys.argv[2]
for lock in cache.glob("*.lock"):
    try:
        if lock.read_text().strip() == pid:
            lock.unlink()
    except OSError:
        pass
PYEOF
    grep -q "^\[cpu\] done" "$LOGDIR/$name.log" && break
    n=$((n + 1)); [ "$n" -ge 200 ] && break
    echo "[$name] exited without done, restart $n" >> "$LOGDIR/$name.log"
    sleep 5
  done
}

gpu_worker() {
  local n=0 pid now mtime
  while :; do
    grep -q "^\[gpu\] done" "$LOGDIR/gpu.log" 2>/dev/null && break
    TTS_DEVICE=cuda "$PY" "$W" worker gpu --reverse --max-chars 75 "${COMMON[@]}" >> "$LOGDIR/gpu.log" 2>&1 &
    pid=$!
    while kill -0 "$pid" 2>/dev/null; do
      sleep 5
      if grep -q "model loaded" "$LOGDIR/gpu.log" 2>/dev/null; then
        now=$(date +%s); mtime=$(stat -c %Y "$LOGDIR/gpu.log")
        if [ $((now - mtime)) -gt 60 ]; then
          echo "[watchdog] GPU stalled for >60 s, restart $((n + 1))" >> "$LOGDIR/gpu.log"
          kill "$pid" 2>/dev/null
          break
        fi
      fi
    done
    wait "$pid" 2>/dev/null
    "$PY" - "$CACHE" "$pid" <<'EOF'
import sys, pathlib
cache, pid = pathlib.Path(sys.argv[1]), sys.argv[2]
for lock in cache.glob("*.lock"):
    try:
        if lock.read_text().strip() == pid:
            lock.unlink()
    except OSError:
        pass
EOF
    n=$((n + 1)); [ "$n" -ge 200 ] && break
  done
}

cpu_worker cpu_a &
CPU_A=$!
CPU_B=
if [ "${CPU_WORKERS:-2}" -ge 2 ]; then
  sleep 20
  cpu_worker cpu_b &
  CPU_B=$!
fi
gpu_worker &
GPU=$!
echo "started: cpu_a=$CPU_A cpu_b=$CPU_B gpu_loop=$GPU (logs in $LOGDIR)"
wait "$GPU"
wait "$CPU_A" $CPU_B 2>/dev/null
"$PY" "$W" assemble "${COMMON[@]}" && echo "VOICE ALL DONE: $OUT"
