#!/usr/bin/env bash
# Post one reel to the Facebook Page only (no Instagram / YouTube), for re-running a series on the Page.
#
#   fb_series_post.sh REEL_KEY [--dry-run]
#
# Caption: captions.json REEL_KEY.facebook.caption (with the long-form link), else the Instagram one; cover:
# previews_shorts/covers/REEL_KEY.jpg. Writes the same KEY.fb_status / KEY.fb_posted as scheduled_post.sh, so a
# later scheduled_post.sh run for the key skips Facebook. Removes its own crontab line (tagged "# fbseries:KEY").
set -uo pipefail
export LC_ALL=C.UTF-8 PYTHONIOENCODING=utf-8 PATH="/usr/local/bin:/usr/bin:/bin:$PATH"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PUB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"  # this folder: post_fb_reel.py, config.py
SHORTS="$(python3 "$PUB/config.py" get shorts)"; LOGS="$SHORTS/logs"; mkdir -p "$LOGS"
KEY="${1:?usage: fb_series_post.sh REEL_KEY [--dry-run]}"; DRY="${2:-}"
LOG="$LOGS/$KEY.log"
log() { echo "[$(TZ=Asia/Kolkata date '+%F %T IST')] $*" | tee -a "$LOG"; }
unschedule() { [ -z "$DRY" ] && crontab -l 2>/dev/null | grep -vF "# fbseries:$KEY" | crontab -; }
if [ -e "$LOGS/$KEY.fb_posted" ]; then log "fb series: already on the Page ($(cat "$LOGS/$KEY.fb_posted")), skipping"; unschedule; exit 0; fi
read_field() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1],encoding="utf-8"))[sys.argv[2]]
for k in sys.argv[3:]: d=d[k]
print(d)' "$SHORTS/captions.json" "$KEY" "$@"; }
VIDEO="$SHORTS/$(basename "$(read_field video)")"
CAPTION="$(read_field facebook caption 2>/dev/null)" || CAPTION="$(read_field instagram caption)"
COVER="$SHORTS/covers/$KEY.jpg"; COVER_ARGS=(); [ -f "$COVER" ] && COVER_ARGS=(--cover "$COVER")
OUT="$(python3 "$PUB/post_fb_reel.py" "$VIDEO" --caption "$CAPTION" "${COVER_ARGS[@]}" $DRY 2>&1)"; RC=$?
echo "$OUT" >> "$LOG"
if [ $RC -ne 0 ]; then log "fb series: ERROR $(echo "$OUT" | tail -n 1)"; [ -z "$DRY" ] && echo "ERROR $(echo "$OUT" | tail -n 1)" > "$LOGS/$KEY.fb_status"; unschedule; exit 1; fi
[ -n "$DRY" ] && { log "fb series: $(echo "$OUT" | tail -n 1)"; exit 0; }
LINK="$(echo "$OUT" | grep -o 'https://[^ ]*' | tail -n 1)"
echo "$(TZ=Asia/Kolkata date '+%F %T IST') ${LINK:-published} (fb series)" > "$LOGS/$KEY.fb_posted"
echo "OK ${LINK:-published}" > "$LOGS/$KEY.fb_status"
log "fb series: OK ${LINK:-published}"; unschedule
