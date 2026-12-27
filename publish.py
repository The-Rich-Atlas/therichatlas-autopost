#!/usr/bin/env python3
"""Publish due carousels from queue/ to Instagram (Instagram API with Instagram Login).

Each post is a folder: queue/<slug>/post.json plus its media files.
post.json:
  {
    "publish_at": "2026-12-22T19:30:00+05:30",
    "caption": "Caption text #hashtags",
    "media": ["01.jpg", "02.jpg", "03.mp4"]
  }
Posts carry Instagram's "AI info" label by default; add "ai_generated": false to a post without AI pictures.
One media file makes a single post; 2 or more make a carousel. Images: JPEG. Video: MP4.
Media must be reachable at MEDIA_BASE_URL/queue/<slug>/<file> (GitHub Pages of this repo).
After publishing, the folder moves to published/<slug>/ with result.json.

Env: IG_TOKEN (Instagram or system-user token), MEDIA_BASE_URL, optional IG_USER_ID, GRAPH_VERSION, DRY_RUN=1.
"""
import datetime as dt
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(ROOT, "queue")
DONE = os.path.join(ROOT, "published")
VERSION = os.environ.get("GRAPH_VERSION", "v24.0")
TOKEN = os.environ.get("IG_TOKEN", "").strip()
# Instagram-login tokens start with "IG"; Facebook/unified-login (system-user) tokens use graph.facebook.com.
HOST = "graph.instagram.com" if TOKEN.startswith("IG") else "graph.facebook.com"
API = f"https://{HOST}/{VERSION}"
IG_USER_ID = os.environ.get("IG_USER_ID", "17841473774784544")  # @therichatlas
BASE_URL = os.environ.get("MEDIA_BASE_URL", "").rstrip("/")
DRY = os.environ.get("DRY_RUN") == "1"
VIDEO_EXT = (".mp4", ".mov")


class NotReady(Exception):
    pass


def call(method, path, **params):
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    if method == "GET":
        req = urllib.request.Request(f"{url}?{data.decode()}")
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} failed: {e.code} {e.read().decode()[:500]}")


def wait_ready(container_id, timeout=600):
    start = time.time()
    while time.time() - start < timeout:
        status = call("GET", container_id, fields="status_code,status").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {container_id} status {status}")
        time.sleep(10)
    raise RuntimeError(f"container {container_id} not ready after {timeout}s")


def item_params(url, carousel):
    p = {"is_carousel_item": "true"} if carousel else {}
    if url.lower().endswith(VIDEO_EXT):
        p.update(media_type="VIDEO" if carousel else "REELS", video_url=url)
    else:
        p.update(image_url=url)
    return p


def media_live(url):
    """True once GitHub Pages serves the file (it deploys a minute or two after a push)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def already_posted(user_id, caption):
    """Guard against a double post if an earlier run published but failed to record it."""
    key = caption.strip()[:120]
    if not key:
        return None
    recent = call("GET", f"{user_id}/media", fields="caption,permalink,timestamp", limit="10").get("data", [])
    for m in recent:
        if (m.get("caption") or "").strip()[:120] == key:
            return m
    return None


def create_post(user_id, ai_label, **params):
    """Prepare the final container and return (container id, whether it has the AI label).

    If Meta rejects the label, prepare it once more without. Containers are unpublished drafts,
    so this can't post twice: media_publish is called once, afterwards, in publish().
    """
    if ai_label:
        try:
            # Only allowed on the post itself; Meta rejects it on carousel children.
            c = call("POST", f"{user_id}/media", is_ai_generated="true", **params)["id"]
            wait_ready(c)
            return c, True
        except RuntimeError as e:
            print(f"AI label not accepted, preparing the post without it: {e}", file=sys.stderr)
    c = call("POST", f"{user_id}/media", **params)["id"]
    wait_ready(c)
    return c, False


def publish(user_id, slug, post):
    urls = [f"{BASE_URL}/queue/{urllib.parse.quote(slug)}/{urllib.parse.quote(m)}" for m in post["media"]]
    caption = post.get("caption", "")
    ai_label = post.get("ai_generated", True)
    if DRY:
        print(f"[dry run] would publish {slug} (AI label: {ai_label}): {urls}")
        return {"dry_run": True}
    missing = [u for u in urls if not media_live(u)]
    if missing:
        raise NotReady(f"media not on Pages yet: {missing[:3]}")
    dup = already_posted(user_id, caption)
    if dup:
        print(f"{slug} is already on Instagram ({dup.get('permalink')}); recording it without posting again")
        return {"media_id": dup.get("id"), "permalink": dup.get("permalink"), "deduplicated": True}
    if len(urls) == 1:
        c, labelled = create_post(user_id, ai_label, caption=caption, **item_params(urls[0], False))
    else:
        children = []
        for u in urls:
            cid = call("POST", f"{user_id}/media", **item_params(u, True))["id"]
            wait_ready(cid)
            children.append(cid)
        c, labelled = create_post(user_id, ai_label, media_type="CAROUSEL", children=",".join(children), caption=caption)
    media_id = call("POST", f"{user_id}/media_publish", creation_id=c)["id"]
    link = call("GET", media_id, fields="permalink").get("permalink")
    return {"media_id": media_id, "permalink": link, "ai_label": labelled}


def main():
    now = dt.datetime.now(dt.timezone.utc)
    due = []
    for slug in sorted(os.listdir(QUEUE)) if os.path.isdir(QUEUE) else []:
        path = os.path.join(QUEUE, slug, "post.json")
        if slug.startswith("_") or not os.path.isfile(path):
            continue
        post = json.load(open(path))
        if dt.datetime.fromisoformat(post["publish_at"]) <= now:
            due.append((slug, post))
    if not due:
        print("nothing due")
        return
    if not DRY and (not TOKEN or not BASE_URL):
        sys.exit("IG_TOKEN and MEDIA_BASE_URL must be set")
    if DRY:
        user_id = "me"
    elif HOST == "graph.instagram.com":
        user_id = call("GET", "me", fields="user_id,username")["user_id"]
    else:
        user_id = IG_USER_ID
    failed = False
    for slug, post in due[:1]:  # one post per run, so a backlog never floods the feed
        try:
            result = publish(user_id, slug, post)
            result["published_at"] = now.isoformat()
            print(f"published {slug}: {result}")
            if not DRY:
                os.makedirs(DONE, exist_ok=True)
                dest = os.path.join(DONE, slug)
                shutil.move(os.path.join(QUEUE, slug), dest)
                json.dump(result, open(os.path.join(dest, "result.json"), "w"), indent=2)
        except NotReady as e:  # Pages still deploying; try again next run without failing
            print(f"waiting: {slug}: {e}")
        except Exception as e:  # leave it in the queue; the next run retries
            print(f"FAILED {slug}: {e}", file=sys.stderr)
            failed = True
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
