"""Rebuild post text from data/posts.csv using Bluesky's public API.

posts.csv publishes only post IDs (AT URIs) and our labels, not post text or
handles. This script fetches the text of every post that still exists, so the
analysis can be reproduced. Posts their authors have deleted are skipped, which
respects those deletions.

No account or API key is needed (public AppView, app.bsky.feed.getPosts).

Usage:
    python3 data/hydrate.py                      # all 1,585 posts
    python3 data/hydrate.py --final-only         # only the 583 annotated posts
Output: data/posts_hydrated.csv (git-ignored)
"""
import argparse
import csv
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ENDPOINT = "https://public.api.bsky.app/xrpc/app.bsky.feed.getPosts"
BATCH = 25  # getPosts accepts at most 25 URIs per request
HERE = Path(__file__).resolve().parent


def fetch(uris):
    query = urllib.parse.urlencode([("uris", u) for u in uris])
    with urllib.request.urlopen(f"{ENDPOINT}?{query}", timeout=30) as resp:
        return json.load(resp)["posts"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--final-only", action="store_true", help="only posts with a topic label")
    args = ap.parse_args()

    with open(HERE / "posts.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if args.final_only:
        rows = [r for r in rows if r["final_eligible"] == "Y"]

    found = {}
    uris = [r["at_uri"] for r in rows]
    for i in range(0, len(uris), BATCH):
        for post in fetch(uris[i:i + BATCH]):
            found[post["uri"]] = post
        time.sleep(0.2)  # stay well under the public rate limit

    out_path = HERE / "posts_hydrated.csv"
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        fields = list(rows[0].keys()) + ["author_handle", "text", "likes"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            post = found.get(r["at_uri"])
            if post is None:
                continue  # deleted or unavailable
            writer.writerow({**r,
                             "author_handle": post["author"]["handle"],
                             "text": post["record"].get("text", ""),
                             "likes": post.get("likeCount", 0)})
    print(f"{len(found)} of {len(rows)} posts still available; wrote {out_path.name}")


if __name__ == "__main__":
    main()
