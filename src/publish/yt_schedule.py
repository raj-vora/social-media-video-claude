"""Upload a scheduled reel to YouTube ahead of time, as private with publishAt = its cron slot, so YouTube
publishes it even if this server is down. Writes previews_shorts/logs/KEY.yt_posted, which makes
scheduled_post.sh skip YouTube at posting time.

  python yt_schedule.py KEY [KEY ...] [--dry-run]       # times come from the crontab line tagged "# post:KEY"
"""
import datetime as dt, json, os, re, subprocess, sys
from zoneinfo import ZoneInfo

import config as CFG  # publishing accounts and folders
ROOT = CFG.ROOT
SHORTS = CFG.shorts_dir()
LOCAL = ZoneInfo("America/New_York")  # the server's cron clock


def slot(key, cron):
    for line in cron.splitlines():
        if line.strip().endswith(f"# post:{key}") and not line.startswith("#"):
            mi, hr, dom, mon = line.split()[:4]
            now = dt.datetime.now(LOCAL)
            t = dt.datetime(now.year, int(mon), int(dom), int(hr), int(mi), tzinfo=LOCAL)
            return t if t > now else t.replace(year=now.year + 1)
    sys.exit(f"{key}: no crontab line tagged # post:{key}")


def main():
    keys = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    cron = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
    caps = json.load(open(os.path.join(SHORTS, "captions.json"), encoding="utf-8"))
    for key in keys:
        marker = os.path.join(SHORTS, "logs", f"{key}.yt_posted")
        if os.path.exists(marker):
            print(f"{key}: already on YouTube ({open(marker).read().strip()})"); continue
        e = caps[key]; t = slot(key, cron)
        publish = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        lang = (re.search(r"_(hi|en|mr|gu)_[A-E]$", key) or [None, "hi"])[1]
        video = os.path.join(SHORTS, os.path.basename(e["video"]))
        cmd = ["python3", CFG.paths()["post_reel"], video, "--only", "youtube",
               "--yt-lang", lang, "--yt-publish-at", publish, "--title", e["youtube"]["title"],
               "--caption", e["youtube"]["description"]] + (["--dry-run"] if dry else [])
        cover = os.path.join(SHORTS, "covers", f"{key}.jpg")
        if os.path.exists(cover):
            cmd += ["--yt-thumbnail", cover]
        r = subprocess.run(cmd, capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip().splitlines()
        if r.returncode:
            print(f"{key}: ERROR {out[-1] if out else ''}"); continue
        link = re.findall(r"https://\S+", out[-1])
        print(f"{key}: {out[-1]}  [slot {t:%a %d %b %H:%M %Z}]")
        if not dry and link:
            ist = t.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M IST")
            open(marker, "w").write(f"{link[0]} (uploaded {dt.datetime.now(LOCAL):%d %b %H:%M %Z}, YouTube publishes {ist})\n")
            open(os.path.join(SHORTS, "logs", f"{key}.yt_status"), "w").write(f"OK {link[0]} (scheduled {ist})\n")


if __name__ == "__main__":
    main()
