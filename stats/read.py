#!/usr/bin/env python3
"""Read-only Instagram numbers. Posts, follows, likes and comments nothing.

Writes JSON to stdout. Logs of this public repo are public, so the workflow encrypts it.
Usage: read.py [own] [handle ...]   own = our page; handles = public professional pages.
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

TOKEN = os.environ["IG_TOKEN"].strip()
ID = os.environ.get("IG_USER_ID", "17841473774784544")
API = "https://graph.facebook.com/v24.0/"


def get(path, **params):
    params["access_token"] = TOKEN
    try:
        with urllib.request.urlopen(API + path + "?" + urllib.parse.urlencode(params), timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode()[:400]}


def own():
    out = {"profile": get(ID, fields="username,followers_count,follows_count,media_count"), "account": {}, "posts": []}
    now = int(dt.datetime.now(dt.timezone.utc).timestamp())
    for m in ("reach", "views", "profile_views", "total_interactions", "accounts_engaged", "follows_and_unfollows"):
        out["account"][m] = get(f"{ID}/insights", metric=m, period="day", metric_type="total_value",
                                since=now - 7 * 86400, until=now)
    media = get(f"{ID}/media", fields="id,caption,permalink,timestamp,media_type,like_count,comments_count", limit=30)
    if "error" in media:
        out["media_error"] = media["error"]
    for p in media.get("data", []):
        p["caption"] = (p.get("caption") or "")[:80]
        p["insights"] = {}
        for m in ("views", "reach", "saved", "shares", "follows", "profile_visits"):
            r = get(f"{p['id']}/insights", metric=m)
            p["insights"][m] = r["data"][0]["values"][0]["value"] if r.get("data") else r
        out["posts"].append(p)
    return out


def page(handle):
    f = ("business_discovery.username(%s){username,name,biography,followers_count,media_count,"
         "media.limit(6){caption,permalink,timestamp,media_type,like_count,comments_count}}" % handle)
    return get(ID, fields=f)


args = sys.argv[1:] or ["own"]
print(json.dumps({"read_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                  **{a: own() if a == "own" else page(a) for a in args}}))
