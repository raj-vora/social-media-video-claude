#!/usr/bin/env bash
# Voice, Whisper-check and render several longform scripts one after the other (never voicing and rendering at
# the same time: a CPU voice worker next to an ffmpeg render gets killed for lack of memory).
#
#   bash src/render/longform_queue.sh TOOL SCRIPT_DIR STEM [STEM ...]
#   e.g. bash src/render/longform_queue.sh gold-2026/tools/make_gold_longform.py gold-2026/scripts \
#            longform_04_gold_dip_mr longform_04_gold_dip_gu
#
# TOOL is a series renderer that takes "STEM audio" and "STEM video" (see gold-2026/tools/make_gold_longform.py).
# Each STEM ends in its language (_hi, _en, _mr, _gu), which picks the speaker and the voice text path.
# Per stem: run_longform_voice.sh (CPU_WORKERS, default 1, plus the GPU worker) -> asr_longform.py (flags in
# <voice dir>/asr_check.json) -> TOOL audio -> TOOL video. Flagged takes are not re-rolled automatically:
# fix them, then re-run TOOL STEM audio/video. Logs: .cache/longform_queue/<stem>.log, summary in queue.log.
# Works for any script in the ### [m:ss] / **VO:** shape, shorts included (VOICE_ROOT sets where voice folders go;
# e.g. gold deep dives: TOOL=gold-2026/tools/make_gold_deep_dive.py, SCRIPT_DIR=gold-2026/scripts/shorts).
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 1
PY="$ROOT/.venv-tts/bin/python"
TOOL=$1; DIR=$2; shift 2
LOGS="$ROOT/.cache/longform_queue"; mkdir -p "$LOGS"

for STEM in "$@"; do
  LANG_CODE="${STEM##*_}"
  SCRIPT="$DIR/$STEM.md"
  LOG="$LOGS/$STEM.log"
  echo "$(date '+%F %T') start $STEM" >> "$LOGS/queue.log"
  # VOICE_ROOT: where per-script voice folders go (default <script dir>/../assets/voiceover)
  VOICE_DIR="${VOICE_ROOT:-$(dirname "$SCRIPT")/../assets/voiceover}/$LANG_CODE/$STEM"
  mkdir -p "$VOICE_DIR"
  CPU_WORKERS="${CPU_WORKERS:-1}" bash src/voice/run_longform_voice.sh "$SCRIPT" "$("$PY" src/voice/languages.py speaker "$LANG_CODE")" "$LANG_CODE" "$VOICE_DIR" "$LANG_CODE" >> "$LOG" 2>&1
  "$PY" src/voice/asr_longform.py --script "$SCRIPT" --lang "$LANG_CODE" --text-lang "$LANG_CODE" \
      --json "$VOICE_DIR/asr_check.json" >> "$LOG" 2>&1
  FLAGS=$(grep -o "[0-9]* flagged" "$LOG" | tail -1)
  "$PY" "$TOOL" "$STEM" audio >> "$LOG" 2>&1 && "$PY" "$TOOL" "$STEM" video >> "$LOG" 2>&1
  echo "$(date '+%F %T') done  $STEM (exit $?, asr: ${FLAGS:-?})" >> "$LOGS/queue.log"
done
echo "$(date '+%F %T') QUEUE DONE" >> "$LOGS/queue.log"
