"""Publishing settings, shared by post_reel.py, post_fb_reel.py, yt_schedule.py and the shell wrappers.

Accounts live in accounts.json: the secrets folder (.secrets), the Facebook Page id (optional), the default title,
caption and tags. The account is chosen by PUBLISH_ACCOUNT, else accounts.json "default".
Folders can be moved with PUBLISH_SHORTS (default previews_shorts) and PUBLISH_SECRETS (default: the account's secrets).

  python3 config.py get shorts          print one path or value (the shell wrappers use this)
  python3 config.py show                print the active account
"""
import json
import os
import sys

PUBLISH_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(PUBLISH_DIR, "..", ".."))


def _load():
    return json.load(open(os.path.join(PUBLISH_DIR, "accounts.json"), encoding="utf-8"))


def account(name=None):
    """The active account's settings, with its folders resolved to absolute paths."""
    cfg = _load()
    name = name or os.environ.get("PUBLISH_ACCOUNT") or cfg["default"]
    if name not in cfg["accounts"]:
        sys.exit(f"unknown publishing account '{name}' (accounts.json has: {', '.join(cfg['accounts'])})")
    acc = dict(cfg["accounts"][name], name=name)
    secrets = os.environ.get("PUBLISH_SECRETS") or acc["secrets"]
    acc["secrets"] = secrets if os.path.isabs(secrets) else os.path.join(ROOT, secrets)
    return acc


def shorts_dir():
    d = os.environ.get("PUBLISH_SHORTS") or "previews_shorts"
    return d if os.path.isabs(d) else os.path.join(ROOT, d)


def paths():
    shorts = shorts_dir()
    return {
        "root": ROOT,
        "publish": PUBLISH_DIR,
        "shorts": shorts,
        "logs": os.path.join(shorts, "logs"),
        "covers": os.path.join(shorts, "covers"),
        "captions": os.path.join(shorts, "captions.json"),
        "secrets": account()["secrets"],
        "post_reel": os.path.join(PUBLISH_DIR, "post_reel.py"),
        "post_fb_reel": os.path.join(PUBLISH_DIR, "post_fb_reel.py"),
    }


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "get":
        p = paths()
        if sys.argv[2] in p:
            print(p[sys.argv[2]])
        else:
            print(account()[sys.argv[2]] if sys.argv[2] in account() else "")
    elif len(sys.argv) == 2 and sys.argv[1] == "show":
        acc = account()
        print(json.dumps({k: v for k, v in acc.items() if k not in ("default_caption", "default_title")}, ensure_ascii=False, indent=2))
    else:
        sys.exit(__doc__)
