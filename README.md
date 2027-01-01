# The Rich Atlas: auto-posting

Posts carousels to @therichatlas on schedule through the official Instagram API (Instagram Login, no Facebook Page needed).

- `queue/<slug>/` holds one post: `post.json` (time, caption, media order) and the slides (JPEG images, MP4 video).
- Every 30 minutes GitHub Actions runs `publish.py`, which publishes the oldest due post (one per run) and moves it to `published/<slug>/` with its link.
- Approval: new posts arrive as pull requests. Merging one approves it; nothing in a PR is posted until it is merged.
- Media are served from this repo's GitHub Pages site, so the repo is public. The token is a GitHub secret and is never in the files.

- AI label: every post gets Instagram's "AI info" label. Add `"ai_generated": false` to `post.json` for a post without AI pictures. If Meta rejects the label, the post goes up without it and `result.json` says `"ai_label": false`, so it can be added by hand.

- Numbers: every night `stats/track.py` saves followers, likes and comments to `stats/page.csv` and `stats/posts.csv`. Views, reach and saves need the extra permission `instagram_manage_insights`, which the token doesn't have.

## Settings
- Secret `IG_TOKEN`: long-lived Instagram user token (instagram_business_basic + instagram_business_content_publish).
- Secret `GH_PAT` (optional; without it, renew the token by hand every ~55 days): fine-grained token with "Secrets: read and write" on this repo, so the weekly job can refresh `IG_TOKEN`.
- Variable `MEDIA_BASE_URL` (optional): defaults to `https://<owner>.github.io/<repo>`, worked out from wherever the repo lives.
- Pages: Settings > Pages > Deploy from branch `main`, folder `/`.

Test without posting: `DRY_RUN=1 python3 publish.py`.
