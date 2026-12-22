"""Upload a 16:9 long video to YouTube (public), set its custom thumbnail, and print the watch link.

Used before the short/reel posts, so the Facebook caption can carry the long-form link.

  python3 src/publish/upload_longform.py VIDEO --title "..." --desc-file DESC.txt --lang mr --thumb THUMB.jpg
Prints: LONGFORM https://www.youtube.com/watch?v=<id>
"""
import argparse
import contextlib
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post_reel as PR  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--title", required=True)
    ap.add_argument("--desc-file", required=True, help="text file with the description (caption + glossary)")
    ap.add_argument("--lang", default="hi", help="hi, mr or gu")
    ap.add_argument("--thumb", help="custom 1280x720 JPG (set after upload)")
    ap.add_argument("--privacy", default="public")
    ap.add_argument("--publish-at", help="RFC 3339 UTC time; uploads private and YouTube publishes it then")
    a = ap.parse_args()
    desc = open(a.desc_file, encoding="utf-8").read().strip()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        PR.post_youtube(a.video, a.title, desc, "private" if a.publish_at else a.privacy, False, lang=a.lang,
                        publish_at=a.publish_at, thumbnail=a.thumb)
    out = buf.getvalue()
    print(out.strip())
    vid = re.search(r"shorts/([A-Za-z0-9_-]+)", out).group(1)  # post_youtube prints this form for any upload
    print(f"LONGFORM https://www.youtube.com/watch?v={vid}")


if __name__ == "__main__":
    main()
