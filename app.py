from flask import Flask
import os
import re
import shutil
import tempfile
import zipfile
from urllib.parse import urlparse

import instaloader
from flask import Flask, Response, render_template_string, request, stream_with_context

app = Flask(__name__)

RESERVED_PATHS = {"p", "reel", "reels", "stories", "explore", "accounts", "tv"}

HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>iggrab — Direct Chrome Downloader</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f1117; color: #f3f4f6; margin: 0; padding: 2rem 1rem; display: flex; justify-content: center; }
    .card { width: 100%; max-width: 560px; background: #181b23; border: 1px solid #2b3040; border-radius: 14px; padding: 1.75rem; }
    h1 { margin: 0 0 0.5rem; font-size: 1.6rem; }
    p.sub { color: #9ca3af; margin: 0 0 1.25rem; font-size: 0.95rem; }
    label { display: block; font-size: 0.9rem; margin-bottom: 0.4rem; color: #d1d5db; }
    input[type="text"], input[type="number"] { width: 100%; box-sizing: border-box; padding: 0.75rem; border-radius: 8px; border: 1px solid #374151; background: #0f1117; color: #fff; font-size: 1rem; margin-bottom: 1rem; }
    .checks { display: flex; flex-wrap: wrap; gap: 0.9rem; margin-bottom: 1rem; }
    .checks label { display: flex; align-items: center; gap: 0.4rem; margin: 0; cursor: pointer; }
    button { width: 100%; padding: 0.85rem; border: none; border-radius: 8px; background: #ec4899; color: #fff; font-size: 1rem; font-weight: 600; cursor: pointer; }
    button:hover { background: #db2777; }
    .error { background: #3b1219; border: 1px solid #ef4444; color: #fecaca; padding: 0.85rem; border-radius: 8px; margin-bottom: 1rem; font-size: 0.9rem; }
    .note { color: #9ca3af; font-size: 0.82rem; margin-top: 1rem; line-height: 1.45; }
  </style>
</head>
<body>
  <div class="card">
    <h1>iggrab</h1>
    <p class="sub">Paste a public Instagram profile link or username to download a ZIP directly in Chrome.</p>
    {% if error %}
      <div class="error">{{ error }}</div>
    {% endif %}
    <form method="POST" action="/download">
      <label for="profile_input">Instagram profile URL or username</label>
      <input id="profile_input" name="profile_input" type="text" placeholder="https://www.instagram.com/username/" value="{{ profile_input or '' }}" required />

      <label for="max_posts">Max posts to include (keep low on Vercel to avoid timeouts; 0 = all)</label>
      <input id="max_posts" name="max_posts" type="number" min="0" max="200" value="{{ max_posts }}" />

      <div class="checks">
        <label><input type="checkbox" name="profile_pic" checked /> Profile picture</label>
        <label><input type="checkbox" name="posts" checked /> Posts & Reels</label>
        <label><input type="checkbox" name="videos" checked /> Include videos</label>
        <label><input type="checkbox" name="metadata" /> JSON & captions</label>
      </div>

      <button type="submit">Download ZIP in Chrome</button>
    </form>
    <p class="note">
      Public profiles download without login. Private profiles, stories, highlights, or profiles blocked by Instagram on cloud IPs require running <code>iggrab web</code> locally on your PC.
    </p>
  </div>
</body>
</html>
"""


@app.route("/")
def parse_username(raw: str) -> str:
    text = (raw or "").strip()
    if "instagram.com" in text.lower():
        if not text.startswith(("http://", "https://")):
            text = "https://" + text
        parts = [p for p in urlparse(text).path.split("/") if p]
        text = parts[0] if parts else ""
    text = text.lstrip("@").strip().strip("/")
    if text.lower() in RESERVED_PATHS:
        raise ValueError("Paste an Instagram profile link, not a single post or reel link.")
    if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", text):
        raise ValueError("Enter a valid Instagram username or profile URL.")
    return text


@app.route("/", methods=["GET"])
def home():
    return "Flask is running on Vercel. Ready for iggrab routes."
    return render_template_string(HTML_PAGE, error=None, profile_input="", max_posts=12)


@app.route("/download", methods=["POST"])
def download():
    raw_input = request.form.get("profile_input", "")
    include_pic = "profile_pic" in request.form
    include_posts = "posts" in request.form
    include_videos = "videos" in request.form
    include_metadata = "metadata" in request.form

    try:
        max_posts = max(0, int(request.form.get("max_posts", "12") or 0))
    except ValueError:
        max_posts = 12

    try:
        username = parse_username(raw_input)
    except ValueError as exc:
        return render_template_string(
            HTML_PAGE, error=str(exc), profile_input=raw_input, max_posts=max_posts
        ), 400

    if not include_pic and not include_posts:
        return render_template_string(
            HTML_PAGE,
            error="Select at least Profile picture or Posts & Reels.",
            profile_input=raw_input,
            max_posts=max_posts,
        ), 400

    work_dir = tempfile.mkdtemp(prefix="iggrab_", dir="/tmp")
    media_dir = os.path.join(work_dir, "media")
    os.makedirs(media_dir, exist_ok=True)
    zip_path = os.path.join(work_dir, f"{username}.zip")

    try:
        loader = instaloader.Instaloader(
            dirname_pattern=os.path.join(media_dir, "{target}"),
            save_metadata=include_metadata,
            download_pictures=True,
            download_videos=include_videos,
            download_video_thumbnails=False,
            download_geotags=False,
            download_comments=False,
            post_metadata_txt_pattern=None if include_metadata else "",
            max_connection_attempts=1,
            quiet=True,
        )

        profile = instaloader.Profile.from_username(loader.context, username)

        if profile.is_private:
            shutil.rmtree(work_dir, ignore_errors=True)
            return render_template_string(
                HTML_PAGE,
                error=f"@{username} is a private profile. Run iggrab web locally with Instagram login to download it.",
                profile_input=raw_input,
                max_posts=max_posts,
            ), 403

        if include_pic:
            loader.download_profilepic(profile)

        if include_posts:
            for idx, post in enumerate(profile.get_posts()):
                if max_posts and idx >= max_posts:
                    break
                loader.download_post(post, target=username)

        file_count = 0
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
            for root, _, files in os.walk(media_dir):
                for name in files:
                    full_path = os.path.join(root, name)
                    arcname = os.path.relpath(full_path, media_dir)
                    zf.write(full_path, arcname)
                    file_count += 1

        if file_count == 0:
            shutil.rmtree(work_dir, ignore_errors=True)
            return render_template_string(
                HTML_PAGE,
                error=f"No downloadable files were found for @{username}.",
                profile_input=raw_input,
                max_posts=max_posts,
            ), 404

    except instaloader.exceptions.ProfileNotExistsException:
        shutil.rmtree(work_dir, ignore_errors=True)
        return render_template_string(
            HTML_PAGE,
            error=f"Profile @{username} does not exist.",
            profile_input=raw_input,
            max_posts=max_posts,
        ), 404
    except Exception as exc:
        shutil.rmtree(work_dir, ignore_errors=True)
        return render_template_string(
            HTML_PAGE,
            error=f"Instagram rejected the request from Vercel's server: {exc}",
            profile_input=raw_input,
            max_posts=max_posts,
        ), 502

    def generate():
        try:
            with open(zip_path, "rb") as f:
                while chunk := f.read(64 * 1024):
                    yield chunk
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    return Response(
        stream_with_context(generate()),
        mimetype="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{username}.zip"',
            "Cache-Control": "no-store",
        },
    )
