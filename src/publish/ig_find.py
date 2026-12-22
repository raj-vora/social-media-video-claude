"""Print the permalink of an Instagram reel published since a time whose caption starts like the given one.

Used by scheduled_post.sh after a failed Instagram attempt: media_publish sometimes returns an error although the
reel went live, so the wrapper checks the feed before retrying, which keeps a reel from being posted twice.

  python3 ig_find.py SINCE_EPOCH CAPTION_FILE      exit 0 + permalink if found, exit 1 if not
"""
import json, os, sys, urllib.parse, urllib.request
from datetime import datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
meta = json.load(open(os.path.join(ROOT, ".secrets", "meta.json"), encoding="utf-8"))
since = float(sys.argv[1])
want = " ".join(open(sys.argv[2], encoding="utf-8").read().split())[:80]
q = urllib.parse.urlencode({"fields": "timestamp,permalink,caption", "limit": 10, "access_token": meta["token"]})
with urllib.request.urlopen(f"https://graph.facebook.com/v23.0/{meta['ig_user_id']}/media?{q}", timeout=60) as r:
    items = json.load(r).get("data", [])
for m in items:
    ts = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp()
    if ts >= since - 120 and " ".join(m.get("caption", "").split())[:80] == want:
        print(m["permalink"])
        sys.exit(0)
sys.exit(1)
