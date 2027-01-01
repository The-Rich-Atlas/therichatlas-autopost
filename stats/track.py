#!/usr/bin/env python3
"""Save today's public numbers for @therichatlas. Read-only on Instagram.

stats/page.csv   one row per day: followers, following, posts, total likes and comments
stats/posts.csv  one row per post per day: likes and comments
A second run on the same day (India time) replaces that day's rows.
Only numbers anyone can see on the profile are saved, because this repo is public.
"""
import csv
import datetime as dt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from publish import HOST, IG_USER_ID, TOKEN, call  # noqa: E402

PAGE = ["date", "followers", "following", "posts", "likes", "comments"]
POSTS = ["date", "permalink", "posted_at", "likes", "comments"]


def save(name, header, day, rows):
    path = os.path.join(HERE, name)
    old = []
    if os.path.exists(path):
        with open(path, newline="") as f:
            old = [r for r in csv.DictReader(f) if r["date"] != day]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, header, lineterminator="\n")
        w.writeheader()
        w.writerows(old + rows)


def main():
    if not TOKEN:
        sys.exit("IG_TOKEN must be set")
    me = "me" if HOST == "graph.instagram.com" else IG_USER_ID
    day = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).date().isoformat()
    p = call("GET", me, fields="followers_count,follows_count,media_count")
    media = call("GET", f"{me}/media", fields="permalink,timestamp,like_count,comments_count", limit="100")["data"]
    # like_count is missing when likes are hidden on a post
    posts = [{"date": day, "permalink": m["permalink"], "posted_at": m["timestamp"],
              "likes": m.get("like_count", ""), "comments": m.get("comments_count", "")} for m in media]
    row = {"date": day, "followers": p["followers_count"], "following": p["follows_count"], "posts": p["media_count"],
           "likes": sum(x["likes"] or 0 for x in posts), "comments": sum(x["comments"] or 0 for x in posts)}
    save("posts.csv", POSTS, day, posts)
    save("page.csv", PAGE, day, [row])
    print(row)


if __name__ == "__main__":
    main()
