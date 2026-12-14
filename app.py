import re
import time
from urllib.parse import urlparse

import instaloader
import requests
from flask import Flask, Response, jsonify, render_template_string, request, stream_with_context

app = Flask(__name__)

RESERVED_PATHS = {"p", "reel", "reels", "stories", "explore", "accounts", "tv"}
ALLOWED_MEDIA_DOMAINS = ("cdninstagram.com", "fbcdn.net", "instagram.com")


class RateLimitWait(Exception):
    def __init__(self, wait_seconds: float):
        super().__init__(f"Rate limited for {wait_seconds:.0f}s")
        self.wait_seconds = wait_seconds


class FastFailRateController(instaloader.RateController):
    def sleep(self, secs: float) -> None:
        if secs > 5:
            raise RateLimitWait(secs)
        time.sleep(secs)


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>iggrab — Continuous Chrome Downloader</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f1117; color: #f3f4f6; margin: 0; padding: 2rem 1rem; display: flex; justify-content: center; }
    .card { width: 100%; max-width: 640px; background: #181b23; border: 1px solid #2b3040; border-radius: 14px; padding: 1.75rem; }
    h1 { margin: 0 0 0.4rem; font-size: 1.6rem; }
    p.sub { color: #9ca3af; margin: 0 0 1.25rem; font-size: 0.94rem; }
    label { display: block; font-size: 0.9rem; margin-bottom: 0.35rem; color: #d1d5db; }
    input[type="text"], input[type="number"] { width: 100%; padding: 0.72rem; border-radius: 8px; border: 1px solid #374151; background: #0f1117; color: #fff; font-size: 0.98rem; margin-bottom: 0.95rem; }
    .checks { display: flex; flex-wrap: wrap; gap: 0.9rem; margin-bottom: 1rem; }
    .checks label { display: flex; align-items: center; gap: 0.4rem; margin: 0; cursor: pointer; }
    .row { display: flex; gap: 0.65rem; flex-wrap: wrap; margin-bottom: 0.9rem; }
    button { padding: 0.78rem 1.1rem; border: none; border-radius: 8px; font-size: 0.96rem; font-weight: 600; cursor: pointer; }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    .btn-primary { background: #ec4899; color: #fff; flex: 1; }
    .btn-primary:hover:not(:disabled) { background: #db2777; }
    .btn-secondary { background: #262b38; color: #e5e7eb; border: 1px solid #3b4254; }
    .btn-secondary:hover:not(:disabled) { background: #313849; }
    .btn-danger { background: #991b1b; color: #fff; }
    .folder-pill { font-size: 0.85rem; color: #a7f3d0; margin: -0.3rem 0 1rem; }
    .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.5rem; margin: 1rem 0; }
    .stat { background: #0f1117; border: 1px solid #2b3040; border-radius: 8px; padding: 0.6rem; text-align: center; }
    .stat strong { display: block; font-size: 1.15rem; color: #fff; }
    .stat span { font-size: 0.76rem; color: #9ca3af; }
    .status-bar { background: #111827; border: 1px solid #374151; border-radius: 8px; padding: 0.75rem; font-size: 0.9rem; margin-bottom: 0.8rem; color: #e5e7eb; }
    .log { background: #0b0d12; border: 1px solid #252a36; border-radius: 8px; padding: 0.75rem; height: 220px; overflow-y: auto; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.8rem; line-height: 1.45; color: #cbd5e1; white-space: pre-wrap; }
    .note { color: #9ca3af; font-size: 0.8rem; margin-top: 0.9rem; line-height: 1.45; }
  </style>
</head>
<body>
  <div class="card">
    <h1>iggrab</h1>
    <p class="sub">Downloads a full public Instagram profile continuously in small batches so Vercel never times out.</p>

    <label for="profileInput">Instagram profile URL or username</label>
    <input id="profileInput" type="text" placeholder="https://www.instagram.com/username/" />

    <label for="batchSize">Posts per batch (8–12 recommended to stay fast)</label>
    <input id="batchSize" type="number" min="3" max="20" value="10" />

    <div class="checks">
      <label><input id="optPic" type="checkbox" checked /> Profile picture</label>
      <label><input id="optPosts" type="checkbox" checked /> Posts & Reels</label>
      <label><input id="optVideos" type="checkbox" checked /> Include videos</label>
      <label><input id="optCaptions" type="checkbox" /> Save captions (.txt)</label>
    </div>

    <div class="row">
      <button id="pickFolderBtn" class="btn-secondary" type="button">Choose Download Folder</button>
      <button id="startBtn" class="btn-primary" type="button">Start Continuous Download</button>
    </div>
    <div id="folderStatus" class="folder-pill">No folder picked yet — click "Choose Download Folder" to save directly to a Windows folder, or start to use Chrome Downloads.</div>

    <div class="row">
      <button id="pauseBtn" class="btn-secondary" type="button" disabled>Pause</button>
      <button id="stopBtn" class="btn-danger" type="button" disabled>Stop</button>
    </div>

    <div class="stats">
      <div class="stat"><strong id="statSaved">0</strong><span>Saved</span></div>
      <div class="stat"><strong id="statSkipped">0</strong><span>Skipped</span></div>
      <div class="stat"><strong id="statPosts">0 / ?</strong><span>Posts</span></div>
      <div class="stat"><strong id="statBatch">0</strong><span>Batch</span></div>
    </div>

    <div id="statusBar" class="status-bar">Idle. Paste a public Instagram profile link and click Start.</div>
    <div id="logBox" class="log"></div>

    <p class="note">
      Keep this tab open while downloading. If Instagram rate-limits Vercel's IP, the page pauses automatically and resumes from the exact same post.
    </p>
  </div>

<script>
let rootDirHandle = null;
let running = false;
let paused = false;
let stopRequested = false;

const el = (id) => document.getElementById(id);
const logBox = el("logBox");
const statusBar = el("statusBar");

function log(msg) {
  const ts = new Date().toLocaleTimeString();
  logBox.textContent += `[${ts}] ${msg}\\n`;
  logBox.scrollTop = logBox.scrollHeight;
}

function setStatus(msg) {
  statusBar.textContent = msg;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function countdown(seconds, reason) {
  for (let s = seconds; s > 0; s--) {
    if (stopRequested) return;
    setStatus(`${reason} Auto-resuming in ${s}s...`);
    await sleep(1000);
  }
}

async function waitWhilePaused() {
  while (paused && !stopRequested) {
    setStatus("Paused. Click Resume to keep downloading.");
    await sleep(400);
  }
}

if (!("showDirectoryPicker" in window)) {
  el("pickFolderBtn").disabled = true;
  el("folderStatus").textContent = "Direct folder picker requires desktop Chrome/Edge — files will save to your Chrome Downloads folder.";
}

el("pickFolderBtn").addEventListener("click", async () => {
  try {
    rootDirHandle = await window.showDirectoryPicker({ mode: "readwrite" });
    el("folderStatus").textContent = `Saving directly into folder: ${rootDirHandle.name}\\<username>\\ (existing files will be skipped automatically)`;
    log(`Selected folder: ${rootDirHandle.name}`);
  } catch (err) {
    if (err.name !== "AbortError") log(`Folder picker error: ${err.message}`);
  }
});

el("pauseBtn").addEventListener("click", () => {
  paused = !paused;
  el("pauseBtn").textContent = paused ? "Resume" : "Pause";
  log(paused ? "Paused by user." : "Resumed by user.");
});

el("stopBtn").addEventListener("click", () => {
  stopRequested = true;
  paused = false;
  log("Stop requested — finishing current file...");
});

async function saveBlobToFolder(dirHandle, filename, blob) {
  try {
    await dirHandle.getFileHandle(filename);
    return "skipped";
  } catch (_) {}
  const fileHandle = await dirHandle.getFileHandle(filename, { create: true });
  const writable = await fileHandle.createWritable();
  await writable.write(blob);
  await writable.close();
  return "saved";
}

function triggerBrowserDownload(filename, blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

async function fetchMediaBlob(mediaUrl) {
  const proxyUrl = `/api/proxy?url=${encodeURIComponent(mediaUrl)}`;
  for (let attempt = 1; attempt <= 2; attempt++) {
    const res = await fetch(proxyUrl);
    if (res.ok) return await res.blob();
    if (attempt < 2) await sleep(1500);
  }
  throw new Error("Media proxy failed");
}

el("startBtn").addEventListener("click", async () => {
  const profileInput = el("profileInput").value.trim();
  if (!profileInput) {
    setStatus("Enter an Instagram profile link or username first.");
    return;
  }

  running = true;
  paused = false;
  stopRequested = false;
  logBox.textContent = "";

  el("startBtn").disabled = true;
  el("pickFolderBtn").disabled = true;
  el("pauseBtn").disabled = false;
  el("pauseBtn").textContent = "Pause";
  el("stopBtn").disabled = false;

  let cursor = null;
  let batchNum = 0;
  let savedCount = 0;
  let skippedCount = 0;
  let postsSeen = 0;
  let totalPosts = "?";
  let targetDirHandle = null;
  let consecutiveErrors = 0;

  const updateStats = () => {
    el("statSaved").textContent = String(savedCount);
    el("statSkipped").textContent = String(skippedCount);
    el("statPosts").textContent = `${postsSeen} / ${totalPosts}`;
    el("statBatch").textContent = String(batchNum);
  };
  updateStats();

  try {
    while (!stopRequested) {
      await waitWhilePaused();
      if (stopRequested) break;

      batchNum += 1;
      updateStats();
      setStatus(`Fetching batch #${batchNum} from Instagram...`);

      let res, data;
      try {
        res = await fetch("/api/batch", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            profile_input: profileInput,
            cursor,
            batch_size: parseInt(el("batchSize").value, 10) || 10,
            include_pic: el("optPic").checked,
            include_posts: el("optPosts").checked,
            include_videos: el("optVideos").checked,
            include_captions: el("optCaptions").checked,
          }),
        });
        data = await res.json();
      } catch (err) {
        consecutiveErrors += 1;
        log(`Network/timeout hiccup on batch #${batchNum}: ${err.message}`);
        if (consecutiveErrors >= 5) {
          setStatus("Stopped after 5 consecutive server errors.");
          break;
        }
        batchNum -= 1;
        await countdown(15, "Connection hiccup.");
        continue;
      }

      if (!res.ok && !data.rate_limited) {
        log(`Error: ${data.error || "Unknown error"}`);
        setStatus(`Stopped: ${data.error || "Request failed"}`);
        break;
      }

      consecutiveErrors = 0;

      if (data.total_posts !== undefined && data.total_posts !== null) {
        totalPosts = data.total_posts;
      }

      if (rootDirHandle && !targetDirHandle && data.username) {
        targetDirHandle = await rootDirHandle.getDirectoryHandle(data.username, { create: true });
      }

      const items = data.items || [];
      postsSeen += data.posts_in_batch || 0;
      updateStats();

      if (items.length > 0) {
        log(`Batch #${batchNum}: downloading ${items.length} file(s)...`);
      }

      for (const item of items) {
        await waitWhilePaused();
        if (stopRequested) break;

        try {
          let blob;
          if (item.kind === "text") {
            blob = new Blob([item.text], { type: "text/plain;charset=utf-8" });
          } else {
            setStatus(`Downloading ${item.filename}...`);
            blob = await fetchMediaBlob(item.url);
          }

          if (targetDirHandle) {
            const outcome = await saveBlobToFolder(targetDirHandle, item.filename, blob);
            if (outcome === "skipped") {
              skippedCount += 1;
              log(`  skipped (already exists): ${item.filename}`);
            } else {
              savedCount += 1;
              log(`  saved: ${item.filename}`);
            }
          } else {
            triggerBrowserDownload(item.filename, blob);
            savedCount += 1;
            log(`  downloaded: ${item.filename}`);
            await sleep(300);
          }
          updateStats();
        } catch (fileErr) {
          log(`  failed ${item.filename}: ${fileErr.message}`);
        }
      }

      if (stopRequested) break;

      if (data.cursor !== undefined) {
        cursor = data.cursor;
      }

      if (data.rate_limited) {
        const waitSec = data.retry_after || 45;
        log(`Instagram rate limit hit (${data.error || "429"}). Waiting ${waitSec}s before auto-resuming...`);
        await countdown(waitSec, "Instagram rate limit.");
        continue;
      }

      if (data.done) {
        setStatus(`Finished! Saved ${savedCount} file(s), skipped ${skippedCount}.`);
        log("All available profile items downloaded.");
        break;
      }

      await sleep(1500);
    }

    if (stopRequested) {
      setStatus(`Stopped by user. Saved ${savedCount} file(s), skipped ${skippedCount}.`);
      log("Download stopped.");
    }
  } finally {
    running = false;
    el("startBtn").disabled = false;
    if ("showDirectoryPicker" in window) el("pickFolderBtn").disabled = false;
    el("pauseBtn").disabled = true;
    el("stopBtn").disabled = true;
  }
});
</script>
</body>
</html>
"""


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


def is_allowed_media_url(url: str) -> bool:
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        return False
    return any(host == d or host.endswith("." + d) for d in ALLOWED_MEDIA_DOMAINS)


def make_loader() -> instaloader.Instaloader:
    return instaloader.Instaloader(
        sleep=False,
        quiet=True,
        max_connection_attempts=1,
        request_timeout=20.0,
        fatal_status_codes=[401, 403, 429],
        rate_controller=lambda ctx: FastFailRateController(ctx),
    )


def extract_post_items(post, include_videos: bool, include_captions: bool) -> list[dict]:
    items = []
    base = f"{post.date_utc.strftime('%Y-%m-%d_%H-%M-%S')}_{post.shortcode}"

    if post.typename == "GraphSidecar":
        for idx, node in enumerate(post.get_sidecar_nodes(), start=1):
            if node.is_video:
                if include_videos and node.video_url:
                    items.append({"filename": f"{base}_{idx}.mp4", "url": node.video_url, "kind": "media"})
            elif node.display_url:
                items.append({"filename": f"{base}_{idx}.jpg", "url": node.display_url, "kind": "media"})
    elif post.is_video:
        if include_videos and post.video_url:
            items.append({"filename": f"{base}.mp4", "url": post.video_url, "kind": "media"})
    elif post.url:
        items.append({"filename": f"{base}.jpg", "url": post.url, "kind": "media"})

    if include_captions and post.caption:
        items.append({"filename": f"{base}.txt", "text": post.caption, "kind": "text"})

    return items


@app.route("/", methods=["GET"])
def home():
    return render_template_string(HTML_PAGE)


@app.route("/api/batch", methods=["POST"])
def api_batch():
    payload = request.get_json(silent=True) or {}
    raw_input = payload.get("profile_input", "")
    cursor = payload.get("cursor")
    include_pic = bool(payload.get("include_pic", True))
    include_posts = bool(payload.get("include_posts", True))
    include_videos = bool(payload.get("include_videos", True))
    include_captions = bool(payload.get("include_captions", False))
    batch_size = max(1, min(20, int(payload.get("batch_size") or 10)))

    try:
        username = parse_username(raw_input)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    loader = make_loader()

    try:
        profile = instaloader.Profile.from_username(loader.context, username)
    except instaloader.exceptions.ProfileNotExistsException:
        return jsonify({"error": f"Profile @{username} does not exist."}), 404
    except RateLimitWait as rl:
        return jsonify({
            "username": username,
            "items": [],
            "posts_in_batch": 0,
            "cursor": cursor,
            "done": False,
            "rate_limited": True,
            "retry_after": max(20, min(int(rl.wait_seconds), 90)),
            "error": str(rl),
        }), 429
    except Exception as exc:
        msg = str(exc)
        if any(tok in msg.lower() for tok in ("429", "wait a few minutes", "401", "too many")):
            return jsonify({
                "username": username,
                "items": [],
                "posts_in_batch": 0,
                "cursor": cursor,
                "done": False,
                "rate_limited": True,
                "retry_after": 45,
                "error": msg,
            }), 429
        return jsonify({"error": f"Could not load @{username}: {msg}"}), 502

    if profile.is_private:
        return jsonify({"error": f"@{username} is private. Run iggrab web locally with Instagram login."}), 403

    items = []
    if cursor is None and include_pic and profile.profile_pic_url:
        items.append({
            "filename": f"{username}_profile_pic.jpg",
            "url": profile.profile_pic_url,
            "kind": "media",
        })

    if not include_posts:
        return jsonify({
            "username": username,
            "total_posts": profile.mediacount,
            "posts_in_batch": 0,
            "items": items,
            "cursor": None,
            "done": True,
            "rate_limited": False,
        })

    post_iter = profile.get_posts()
    if cursor:
        try:
            frozen = instaloader.load_structure(loader.context, cursor)
            post_iter.thaw(frozen)
        except Exception as exc:
            return jsonify({"error": f"Could not resume batch cursor: {exc}"}), 400

    posts_done = 0
    exhausted = True
    rate_limited = False
    retry_after = 45
    rate_error = None
    start_ts = time.monotonic()

    try:
        for post in post_iter:
            try:
                items.extend(extract_post_items(post, include_videos, include_captions))
            except RateLimitWait:
                raise
            except Exception:
                pass

            posts_done += 1
            if posts_done >= batch_size or (time.monotonic() - start_ts) >= 15:
                exhausted = False
                break
    except RateLimitWait as rl:
        exhausted = False
        rate_limited = True
        retry_after = max(20, min(int(rl.wait_seconds), 90))
        rate_error = str(rl)
    except Exception as exc:
        msg = str(exc)
        if any(tok in msg.lower() for tok in ("429", "wait a few minutes", "401", "too many")):
            exhausted = False
            rate_limited = True
            retry_after = 45
            rate_error = msg
        else:
            return jsonify({"error": f"Instagram stopped the batch: {msg}"}), 502

    next_cursor = None
    if not exhausted:
        try:
            next_cursor = instaloader.get_json_structure(post_iter.freeze())
        except Exception:
            next_cursor = cursor

    status_code = 429 if rate_limited else 200
    return jsonify({
        "username": username,
        "total_posts": profile.mediacount,
        "posts_in_batch": posts_done,
        "items": items,
        "cursor": next_cursor,
        "done": exhausted and not rate_limited,
        "rate_limited": rate_limited,
        "retry_after": retry_after,
        "error": rate_error,
    }), status_code


@app.route("/api/proxy", methods=["GET"])
def api_proxy():
    media_url = request.args.get("url", "")
    if not is_allowed_media_url(media_url):
        return jsonify({"error": "Invalid media URL."}), 400

    try:
        upstream = requests.get(
            media_url,
            stream=True,
            timeout=25,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36"},
        )
        upstream.raise_for_status()
    except Exception as exc:
        return jsonify({"error": f"Failed to fetch media: {exc}"}), 502

    content_type = upstream.headers.get("Content-Type", "application/octet-stream")

    def generate():
        try:
            for chunk in upstream.iter_content(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    return Response(
        stream_with_context(generate()),
        mimetype=content_type,
        headers={"Cache-Control": "no-store"},
    )
