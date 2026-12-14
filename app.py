import itertools
import os
import re
import time
from urllib.parse import unquote, urlparse

import instaloader
import requests
from flask import Flask, Response, jsonify, render_template_string, request, stream_with_context

app = Flask(__name__)

RESERVED_PATHS = {"p", "reel", "reels", "stories", "explore", "accounts", "tv"}
ALLOWED_MEDIA_DOMAINS = ("cdninstagram.com", "fbcdn.net", "instagram.com")
BATCH_ITEMS = 10
BATCH_MAX_SECONDS = 12.0


class RateLimitWait(Exception):
    def __init__(self, wait_seconds: float):
        super().__init__(f"Rate limited for {wait_seconds:.0f}s")
        self.wait_seconds = wait_seconds


class InvalidSessionError(Exception):
    pass


class FastFailRateController(instaloader.RateController):
    def sleep(self, secs: float) -> None:
        if secs > 4:
            raise RateLimitWait(secs)
        time.sleep(secs)


HTML_PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>iggrab — Unlimited Vercel Downloader</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f1117; color: #f3f4f6; margin: 0; padding: 2rem 1rem; display: flex; justify-content: center; }
    .card { width: 100%; max-width: 660px; background: #181b23; border: 1px solid #2b3040; border-radius: 14px; padding: 1.75rem; }
    h1 { margin: 0 0 0.35rem; font-size: 1.6rem; }
    p.sub { color: #9ca3af; margin: 0 0 1.25rem; font-size: 0.94rem; }
    label { display: block; font-size: 0.88rem; margin-bottom: 0.35rem; color: #d1d5db; }
    input[type="text"], input[type="password"] { width: 100%; padding: 0.72rem; border-radius: 8px; border: 1px solid #374151; background: #0f1117; color: #fff; font-size: 0.96rem; margin-bottom: 0.9rem; }
    .cookie-box { background: #12151d; border: 1px solid #2b3040; border-radius: 10px; padding: 0.9rem; margin-bottom: 1rem; }
    .cookie-hint { font-size: 0.8rem; color: #9ca3af; margin: -0.45rem 0 0; line-height: 1.4; }
    .env-badge { display: inline-block; background: #064e3b; color: #a7f3d0; font-size: 0.78rem; padding: 0.2rem 0.55rem; border-radius: 999px; margin-bottom: 0.5rem; }
    .checks { display: flex; flex-wrap: wrap; gap: 0.95rem; margin-bottom: 1rem; }
    .checks label { display: flex; align-items: center; gap: 0.4rem; margin: 0; cursor: pointer; }
    .row { display: flex; gap: 0.65rem; flex-wrap: wrap; margin-bottom: 0.85rem; }
    button { padding: 0.78rem 1.05rem; border: none; border-radius: 8px; font-size: 0.95rem; font-weight: 600; cursor: pointer; }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    .btn-primary { background: #ec4899; color: #fff; flex: 1; }
    .btn-primary:hover:not(:disabled) { background: #db2777; }
    .btn-resume { background: #059669; color: #fff; width: 100%; margin-bottom: 0.85rem; display: none; }
    .btn-resume:hover:not(:disabled) { background: #047857; }
    .btn-secondary { background: #262b38; color: #e5e7eb; border: 1px solid #3b4254; }
    .btn-secondary:hover:not(:disabled) { background: #313849; }
    .btn-danger { background: #991b1b; color: #fff; }
    .folder-pill { font-size: 0.85rem; color: #a7f3d0; margin: -0.25rem 0 0.95rem; }
    .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.5rem; margin: 0.9rem 0; }
    .stat { background: #0f1117; border: 1px solid #2b3040; border-radius: 8px; padding: 0.6rem; text-align: center; }
    .stat strong { display: block; font-size: 1.12rem; color: #fff; }
    .stat span { font-size: 0.76rem; color: #9ca3af; }
    .status-bar { background: #111827; border: 1px solid #374151; border-radius: 8px; padding: 0.75rem; font-size: 0.9rem; margin-bottom: 0.8rem; color: #e5e7eb; }
    .log { background: #0b0d12; border: 1px solid #252a36; border-radius: 8px; padding: 0.75rem; height: 240px; overflow-y: auto; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.8rem; line-height: 1.45; color: #cbd5e1; white-space: pre-wrap; }
    .note { color: #9ca3af; font-size: 0.8rem; margin-top: 0.9rem; line-height: 1.45; }
  </style>
</head>
<body>
  <div class="card">
    <h1>iggrab — All Posts &amp; Reels</h1>
    <p class="sub">100% browser-based on Vercel. No post limit and no total time limit.</p>

    <label for="profileInput">Instagram profile URL or username</label>
    <input id="profileInput" type="text" placeholder="https://www.instagram.com/username/" />

    <div class="cookie-box">
      {% if has_env_cookie %}
        <div class="env-badge">Server IG_SESSIONID configured</div>
      {% endif %}
      <label for="sessionIdInput">Instagram <code>sessionid</code> cookie {% if has_env_cookie %}(optional override){% else %}(required on Vercel){% endif %}</label>
      <input id="sessionIdInput" type="password" placeholder="Paste your Instagram sessionid cookie value here" autocomplete="off" />
      <p class="cookie-hint">In Chrome on instagram.com: press F12 → Application → Cookies → https://www.instagram.com → copy the Value of <code>sessionid</code>. Only sent to your own Vercel backend.</p>
    </div>

    <div class="checks">
      <label><input id="optPic" type="checkbox" checked /> Profile picture</label>
      <label><input id="optPosts" type="checkbox" checked /> All Posts</label>
      <label><input id="optReels" type="checkbox" checked /> All Reels</label>
      <label><input id="optVideos" type="checkbox" checked /> Videos</label>
      <label><input id="optCaptions" type="checkbox" /> Captions (.txt)</label>
    </div>

    <div class="row">
      <button id="pickFolderBtn" class="btn-secondary" type="button">Choose Download Folder</button>
      <button id="startBtn" class="btn-primary" type="button">Download Everything (Unlimited)</button>
    </div>
    <button id="resumeSavedBtn" class="btn-resume" type="button">Resume Previous Download</button>
    <div id="folderStatus" class="folder-pill">Pick a folder first (recommended) so files save straight into your folder and duplicates are skipped automatically.</div>

    <div class="row">
      <button id="pauseBtn" class="btn-secondary" type="button" disabled>Pause</button>
      <button id="stopBtn" class="btn-danger" type="button" disabled>Stop</button>
      <button id="clearSavedBtn" class="btn-secondary" type="button">Reset Saved Progress</button>
    </div>

    <div class="stats">
      <div class="stat"><strong id="statSaved">0</strong><span>Saved</span></div>
      <div class="stat"><strong id="statSkipped">0</strong><span>Skipped</span></div>
      <div class="stat"><strong id="statPosts">0 / ?</strong><span>Posts</span></div>
      <div class="stat"><strong id="statReels">0</strong><span>Extra Reels</span></div>
    </div>

    <div id="statusBar" class="status-bar">Idle. Paste your sessionid cookie, pick a download folder, and click Download Everything.</div>
    <div id="logBox" class="log"></div>

    <p class="note">
      Keep this tab open while downloading. Progress is saved automatically after every batch so you can resume from the exact same post if you stop or refresh.
    </p>
  </div>

<script>
const STORAGE_KEY = "iggrab_unlimited_state_v2";
const HAS_ENV_COOKIE = {{ 'true' if has_env_cookie else 'false' }};

let rootDirHandle = null;
let wakeLock = null;
let paused = false;
let stopRequested = false;

const el = (id) => document.getElementById(id);
const logBox = el("logBox");
const statusBar = el("statusBar");

function log(msg) {
  const ts = new Date().toLocaleTimeString();
  logBox.textContent += `[${ts}] ${msg}\n`;
  logBox.scrollTop = logBox.scrollHeight;
}

function setStatus(msg) {
  statusBar.textContent = msg;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function loadSavedState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch (_) {
    return null;
  }
}

function saveState(state) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch (_) {}
}

function clearState() {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch (_) {}
  refreshResumeButton();
}

function refreshResumeButton() {
  const saved = loadSavedState();
  const btn = el("resumeSavedBtn");
  if (saved && saved.profileInput && saved.phase !== "done") {
    btn.style.display = "block";
    btn.textContent = `Resume ${saved.username || saved.profileInput} (${saved.postsSeen || 0} posts, ${saved.savedCount || 0} files saved so far)`;
  } else {
    btn.style.display = "none";
  }
}

async function acquireWakeLock() {
  try {
    if ("wakeLock" in navigator) {
      wakeLock = await navigator.wakeLock.request("screen");
    }
  } catch (_) {}
}

async function releaseWakeLock() {
  try {
    if (wakeLock) {
      await wakeLock.release();
      wakeLock = null;
    }
  } catch (_) {}
}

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
  el("folderStatus").textContent = "Direct folder picker requires desktop Chrome/Edge — files will save to Chrome's default Downloads folder.";
}

el("pickFolderBtn").addEventListener("click", async () => {
  try {
    rootDirHandle = await window.showDirectoryPicker({ mode: "readwrite" });
    el("folderStatus").textContent = `Saving directly into: ${rootDirHandle.name}\\<username>\\ (existing files will be skipped automatically)`;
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
  log("Stop requested — progress is saved so you can resume anytime.");
});

el("clearSavedBtn").addEventListener("click", () => {
  clearState();
  log("Cleared saved resume progress.");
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
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      const res = await fetch(proxyUrl);
      if (res.ok) return await res.blob();
    } catch (_) {}
    if (attempt < 3) await sleep(attempt * 2000);
  }
  throw new Error("Media download failed after 3 tries");
}

async function runDownload(resumeState) {
  const profileInput = resumeState ? resumeState.profileInput : el("profileInput").value.trim();
  const sessionid = el("sessionIdInput").value.trim();

  if (!profileInput) {
    setStatus("Enter an Instagram profile link or username first.");
    return;
  }
  if (!sessionid && !HAS_ENV_COOKIE) {
    setStatus("Paste your Instagram sessionid cookie first — Instagram blocks anonymous Vercel requests.");
    log("Missing sessionid cookie. Copy it from Chrome DevTools on instagram.com and paste it into the box above.");
    return;
  }

  el("profileInput").value = profileInput;
  paused = false;
  stopRequested = false;
  if (!resumeState) logBox.textContent = "";

  el("startBtn").disabled = true;
  el("resumeSavedBtn").disabled = true;
  el("pickFolderBtn").disabled = true;
  el("clearSavedBtn").disabled = true;
  el("pauseBtn").disabled = false;
  el("pauseBtn").textContent = "Pause";
  el("stopBtn").disabled = false;

  const state = resumeState ? { ...resumeState } : {
    profileInput,
    username: null,
    phase: "posts",
    cursor: null,
    reelCursor: null,
    reelOffset: 0,
    picDone: false,
    postsSeen: 0,
    reelsSeen: 0,
    totalPosts: "?",
    savedCount: 0,
    skippedCount: 0,
    downloadedFiles: [],
  };

  let verifiedSessionUser = null;
  const downloadedSet = new Set(state.downloadedFiles || []);
  let targetDirHandle = null;
  let retryDelay = 20;

  const updateStats = () => {
    el("statSaved").textContent = String(state.savedCount);
    el("statSkipped").textContent = String(state.skippedCount);
    el("statPosts").textContent = `${state.postsSeen} / ${state.totalPosts}`;
    el("statReels").textContent = String(state.reelsSeen);
  };
  updateStats();

  await acquireWakeLock();
  log(resumeState ? `Resuming ${state.username || profileInput} from ${state.phase} phase...` : `Starting unlimited download for ${profileInput}...`);

  try {
    while (!stopRequested) {
      await waitWhilePaused();
      if (stopRequested) break;

      setStatus(`Fetching next ${state.phase} batch from Instagram...`);

      let res, data;
      try {
        res = await fetch("/api/batch", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            profile_input: state.profileInput,
            sessionid,
            session_user: verifiedSessionUser,
            phase: state.phase,
            cursor: state.cursor,
            reel_cursor: state.reelCursor,
            reel_offset: state.reelOffset,
            include_pic: !state.picDone && el("optPic").checked,
            include_posts: el("optPosts").checked,
            include_reels: el("optReels").checked,
            include_videos: el("optVideos").checked,
            include_captions: el("optCaptions").checked,
          }),
        });
        data = await res.json();
      } catch (err) {
        log(`Server/network hiccup (${err.message}). Retrying in ${retryDelay}s...`);
        await countdown(retryDelay, "Connection hiccup.");
        retryDelay = Math.min(120, retryDelay + 15);
        continue;
      }

      if (data.session_user && !verifiedSessionUser) {
        verifiedSessionUser = data.session_user;
        log(`Authenticated as @${verifiedSessionUser}`);
      }
      if (data.warning) {
        log(`Note: ${data.warning}`);
      }

      if (!res.ok && !data.rate_limited) {
        if ([400, 401, 403, 404].includes(res.status)) {
          log(`Stopped: ${data.error || "Cannot access profile"}`);
          setStatus(`Stopped: ${data.error || "Cannot access profile"}`);
          break;
        }
        log(`Temporary error (${data.error || res.status}). Retrying in ${retryDelay}s...`);
        await countdown(retryDelay, "Temporary server error.");
        retryDelay = Math.min(120, retryDelay + 15);
        continue;
      }

      retryDelay = 20;

      if (data.username) state.username = data.username;
      if (data.total_posts !== undefined && data.total_posts !== null) {
        state.totalPosts = data.total_posts;
      }

      if (rootDirHandle && !targetDirHandle && state.username) {
        targetDirHandle = await rootDirHandle.getDirectoryHandle(state.username, { create: true });
      }

      const items = data.items || [];
      if (state.phase === "posts") {
        state.postsSeen += data.items_in_batch || 0;
      } else if (state.phase === "reels") {
        state.reelsSeen += data.items_in_batch || 0;
      }
      if (data.pic_included) state.picDone = true;
      updateStats();

      for (const item of items) {
        await waitWhilePaused();
        if (stopRequested) break;

        if (!targetDirHandle && downloadedSet.has(item.filename)) {
          state.skippedCount += 1;
          updateStats();
          continue;
        }

        try {
          let blob;
          if (item.kind === "text") {
            blob = new Blob([item.text], { type: "text/plain;charset=utf-8" });
          } else {
            setStatus(`Saving ${item.filename}...`);
            blob = await fetchMediaBlob(item.url);
          }

          if (targetDirHandle) {
            const outcome = await saveBlobToFolder(targetDirHandle, item.filename, blob);
            if (outcome === "skipped") {
              state.skippedCount += 1;
              log(`  skipped (already in folder): ${item.filename}`);
            } else {
              state.savedCount += 1;
              log(`  saved: ${item.filename}`);
            }
          } else {
            triggerBrowserDownload(item.filename, blob);
            state.savedCount += 1;
            log(`  downloaded: ${item.filename}`);
            await sleep(250);
          }
          downloadedSet.add(item.filename);
          updateStats();
        } catch (fileErr) {
          log(`  skipped failed file ${item.filename}: ${fileErr.message}`);
        }
      }

      if (data.cursor !== undefined) state.cursor = data.cursor;
      if (data.reel_cursor !== undefined) state.reelCursor = data.reel_cursor;
      if (data.reel_offset !== undefined) state.reelOffset = data.reel_offset;
      if (data.next_phase) state.phase = data.next_phase;

      state.downloadedFiles = Array.from(downloadedSet).slice(-5000);
      saveState(state);

      if (stopRequested) break;

      if (data.rate_limited) {
        const waitSec = Math.max(25, Math.min(120, data.retry_after || 45));
        log(`Instagram rate limit hit (${data.error || "429"}). Auto-resuming in ${waitSec}s...`);
        await countdown(waitSec, "Instagram rate limit.");
        continue;
      }

      if (data.done || state.phase === "done") {
        state.phase = "done";
        clearState();
        setStatus(`All done! Saved ${state.savedCount} file(s), skipped ${state.skippedCount}.`);
        log("Completed 100% of available posts and reels.");
        break;
      }

      await sleep(1500);
    }

    if (stopRequested) {
      saveState(state);
      setStatus(`Stopped. Saved ${state.savedCount} file(s). Click Resume anytime to continue from this exact spot.`);
    }
  } finally {
    await releaseWakeLock();
    el("startBtn").disabled = false;
    el("resumeSavedBtn").disabled = false;
    el("clearSavedBtn").disabled = false;
    if ("showDirectoryPicker" in window) el("pickFolderBtn").disabled = false;
    el("pauseBtn").disabled = true;
    el("stopBtn").disabled = true;
    refreshResumeButton();
  }
}

el("startBtn").addEventListener("click", () => runDownload(null));
el("resumeSavedBtn").addEventListener("click", () => {
  const saved = loadSavedState();
  if (saved) runDownload(saved);
});

refreshResumeButton();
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


def is_rate_limit_msg(msg: str) -> bool:
    lower = msg.lower()
    return any(tok in lower for tok in ("429", "wait a few minutes", "too many", "rate limit"))


def is_login_redirect_msg(msg: str) -> bool:
    lower = msg.lower()
    return any(tok in lower for tok in ("redirected to login", "login required", "checkpoint", "401"))


def clean_sessionid(raw: str) -> str:
    val = (raw or "").strip().strip('"').strip("'")
    if val.lower().startswith("sessionid="):
        val = val.split("=", 1)[1]
    if ";" in val:
        val = val.split(";", 1)[0]
    return val.strip()


def make_loader() -> instaloader.Instaloader:
    return instaloader.Instaloader(
        sleep=False,
        quiet=True,
        max_connection_attempts=1,
        request_timeout=20.0,
        fatal_status_codes=[401, 403, 429],
        rate_controller=lambda ctx: FastFailRateController(ctx),
    )


def apply_session_cookie(loader: instaloader.Instaloader, sessionid: str, known_user: str | None) -> str | None:
    sid = clean_sessionid(sessionid)
    if not sid:
        return None

    jar = loader.context._session.cookies
    jar.set("sessionid", sid, domain=".instagram.com", path="/")

    decoded_first = unquote(sid).split(":", 1)[0]
    if decoded_first.isdigit():
        jar.set("ds_user_id", decoded_first, domain=".instagram.com", path="/")

    csrftoken = os.environ.get("IG_CSRFTOKEN", "").strip()
    if csrftoken:
        jar.set("csrftoken", csrftoken, domain=".instagram.com", path="/")
        loader.context._session.headers["X-CSRFToken"] = csrftoken

    if known_user:
        loader.context.username = known_user
        return known_user

    logged_user = loader.test_login()
    if not logged_user:
        raise InvalidSessionError(
            "Instagram rejected that sessionid cookie (expired, logged out, or checkpointed). Open instagram.com in Chrome, check your account, and copy a fresh sessionid."
        )
    loader.context.username = logged_user
    return logged_user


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
    has_env_cookie = bool(clean_sessionid(os.environ.get("IG_SESSIONID", "")))
    return render_template_string(HTML_PAGE, has_env_cookie=has_env_cookie)


@app.route("/api/batch", methods=["POST"])
def api_batch():
    payload = request.get_json(silent=True) or {}
    raw_input = payload.get("profile_input", "")
    sessionid = clean_sessionid(payload.get("sessionid", "")) or clean_sessionid(os.environ.get("IG_SESSIONID", ""))
    known_user = (payload.get("session_user") or "").strip() or None
    phase = payload.get("phase") or "posts"
    cursor = payload.get("cursor")
    reel_cursor = payload.get("reel_cursor")
    reel_offset = max(0, int(payload.get("reel_offset") or 0))
    include_pic = bool(payload.get("include_pic", False))
    include_posts = bool(payload.get("include_posts", True))
    include_reels = bool(payload.get("include_reels", True))
    include_videos = bool(payload.get("include_videos", True))
    include_captions = bool(payload.get("include_captions", False))

    try:
        username = parse_username(raw_input)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    loader = make_loader()

    try:
        session_user = apply_session_cookie(loader, sessionid, known_user)
    except InvalidSessionError as exc:
        return jsonify({"error": str(exc)}), 401
    except RateLimitWait as rl:
        return jsonify({
            "username": username,
            "items": [],
            "items_in_batch": 0,
            "next_phase": phase,
            "cursor": cursor,
            "reel_cursor": reel_cursor,
            "reel_offset": reel_offset,
            "done": False,
            "rate_limited": True,
            "retry_after": max(25, min(int(rl.wait_seconds), 120)),
            "error": str(rl),
        }), 429
    except Exception as exc:
        msg = str(exc)
        if is_rate_limit_msg(msg):
            return jsonify({
                "username": username,
                "items": [],
                "items_in_batch": 0,
                "next_phase": phase,
                "cursor": cursor,
                "reel_cursor": reel_cursor,
                "reel_offset": reel_offset,
                "done": False,
                "rate_limited": True,
                "retry_after": 45,
                "error": msg,
            }), 429
        return jsonify({"error": f"Could not verify sessionid cookie: {msg}"}), 401

    try:
        profile = instaloader.Profile.from_username(loader.context, username)
    except instaloader.exceptions.ProfileNotExistsException:
        return jsonify({"error": f"Profile @{username} does not exist."}), 404
    except RateLimitWait as rl:
        return jsonify({
            "username": username,
            "session_user": session_user,
            "items": [],
            "items_in_batch": 0,
            "next_phase": phase,
            "cursor": cursor,
            "reel_cursor": reel_cursor,
            "reel_offset": reel_offset,
            "done": False,
            "rate_limited": True,
            "retry_after": max(25, min(int(rl.wait_seconds), 120)),
            "error": str(rl),
        }), 429
    except Exception as exc:
        msg = str(exc)
        if is_login_redirect_msg(msg):
            return jsonify({
                "error": "Instagram asked for login/checkpoint on this session. Open instagram.com in Chrome, clear any prompt, and paste a fresh sessionid cookie.",
            }), 401
        if is_rate_limit_msg(msg):
            return jsonify({
                "username": username,
                "session_user": session_user,
                "items": [],
                "items_in_batch": 0,
                "next_phase": phase,
                "cursor": cursor,
                "reel_cursor": reel_cursor,
                "reel_offset": reel_offset,
                "done": False,
                "rate_limited": True,
                "retry_after": 45,
                "error": msg,
            }), 429
        return jsonify({"error": f"Could not load @{username}: {msg}"}), 502

    if profile.is_private and not profile.followed_by_viewer and session_user != username:
        return jsonify({"error": f"@{username} is private and your session account does not follow it."}), 403

    items = []
    pic_included = False
    if include_pic and profile.profile_pic_url:
        items.append({
            "filename": f"{username}_profile_pic.jpg",
            "url": profile.profile_pic_url,
            "kind": "media",
        })
        pic_included = True

    if phase == "posts":
        if not include_posts:
            next_phase = "reels" if include_reels else "done"
            return jsonify({
                "username": username,
                "session_user": session_user,
                "total_posts": profile.mediacount,
                "pic_included": pic_included,
                "items": items,
                "items_in_batch": 0,
                "next_phase": next_phase,
                "cursor": None,
                "reel_cursor": reel_cursor,
                "reel_offset": reel_offset,
                "done": next_phase == "done",
                "rate_limited": False,
            })

        post_iter = profile.get_posts()
        if cursor:
            try:
                post_iter.thaw(instaloader.load_structure(loader.context, cursor))
            except Exception as exc:
                return jsonify({"error": f"Saved post cursor expired ({exc}). Click Reset Saved Progress and restart."}), 400

        done_count = 0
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

                done_count += 1
                if done_count >= BATCH_ITEMS or (time.monotonic() - start_ts) >= BATCH_MAX_SECONDS:
                    exhausted = False
                    break
        except RateLimitWait as rl:
            exhausted = False
            rate_limited = True
            retry_after = max(25, min(int(rl.wait_seconds), 120))
            rate_error = str(rl)
        except Exception as exc:
            msg = str(exc)
            if is_login_redirect_msg(msg):
                return jsonify({
                    "error": "Instagram session expired or hit a checkpoint mid-download. Refresh instagram.com, paste a new sessionid, and click Resume.",
                }), 401
            if is_rate_limit_msg(msg):
                exhausted = False
                rate_limited = True
                retry_after = 45
                rate_error = msg
            else:
                return jsonify({"error": f"Instagram stopped the posts batch: {msg}"}), 502

        next_cursor = None
        if not exhausted:
            try:
                next_cursor = instaloader.get_json_structure(post_iter.freeze())
            except Exception:
                next_cursor = cursor
            next_phase = "posts"
        else:
            next_phase = "reels" if include_reels else "done"

        return jsonify({
            "username": username,
            "session_user": session_user,
            "total_posts": profile.mediacount,
            "pic_included": pic_included,
            "items": items,
            "items_in_batch": done_count,
            "next_phase": next_phase,
            "cursor": next_cursor,
            "reel_cursor": reel_cursor,
            "reel_offset": reel_offset,
            "done": next_phase == "done" and not rate_limited,
            "rate_limited": rate_limited,
            "retry_after": retry_after,
            "error": rate_error,
        }), (429 if rate_limited else 200)

    if phase == "reels":
        if not include_reels or not hasattr(profile, "get_reels"):
            return jsonify({
                "username": username,
                "session_user": session_user,
                "total_posts": profile.mediacount,
                "pic_included": pic_included,
                "items": items,
                "items_in_batch": 0,
                "next_phase": "done",
                "done": True,
                "rate_limited": False,
            })

        try:
            reels_iter = profile.get_reels()
        except instaloader.exceptions.LoginRequiredException:
            return jsonify({
                "username": username,
                "session_user": session_user,
                "total_posts": profile.mediacount,
                "pic_included": pic_included,
                "items": items,
                "items_in_batch": 0,
                "next_phase": "done",
                "done": True,
                "rate_limited": False,
                "warning": "Separate Reels tab required fresh login; main grid reels were already downloaded.",
            })
        except Exception as exc:
            msg = str(exc)
            if is_rate_limit_msg(msg):
                return jsonify({
                    "username": username,
                    "session_user": session_user,
                    "items": items,
                    "items_in_batch": 0,
                    "next_phase": "reels",
                    "reel_cursor": reel_cursor,
                    "reel_offset": reel_offset,
                    "done": False,
                    "rate_limited": True,
                    "retry_after": 45,
                    "error": msg,
                }), 429
            return jsonify({
                "username": username,
                "session_user": session_user,
                "total_posts": profile.mediacount,
                "pic_included": pic_included,
                "items": items,
                "items_in_batch": 0,
                "next_phase": "done",
                "done": True,
                "rate_limited": False,
                "warning": f"Skipped separate Reels tab ({msg}); main grid reels were already included.",
            })

        supports_freeze = hasattr(reels_iter, "freeze") and hasattr(reels_iter, "thaw")
        if supports_freeze and reel_cursor:
            try:
                reels_iter.thaw(instaloader.load_structure(loader.context, reel_cursor))
            except Exception:
                reel_cursor = None

        iterable = reels_iter if supports_freeze else itertools.islice(reels_iter, reel_offset, None)

        done_count = 0
        exhausted = True
        rate_limited = False
        retry_after = 45
        rate_error = None
        warning = None
        start_ts = time.monotonic()

        try:
            for reel in iterable:
                try:
                    items.extend(extract_post_items(reel, include_videos, include_captions))
                except RateLimitWait:
                    raise
                except Exception:
                    pass

                done_count += 1
                if not supports_freeze:
                    reel_offset += 1
                if done_count >= BATCH_ITEMS or (time.monotonic() - start_ts) >= BATCH_MAX_SECONDS:
                    exhausted = False
                    break
        except instaloader.exceptions.LoginRequiredException:
            exhausted = True
            warning = "Separate Reels tab required fresh login; main grid reels were already downloaded."
        except RateLimitWait as rl:
            exhausted = False
            rate_limited = True
            retry_after = max(25, min(int(rl.wait_seconds), 120))
            rate_error = str(rl)
        except Exception as exc:
            msg = str(exc)
            if is_rate_limit_msg(msg):
                exhausted = False
                rate_limited = True
                retry_after = 45
                rate_error = msg
            else:
                exhausted = True
                warning = f"Separate Reels tab ended early ({msg}); main grid reels were already included."

        next_reel_cursor = None
        if not exhausted and supports_freeze:
            try:
                next_reel_cursor = instaloader.get_json_structure(reels_iter.freeze())
            except Exception:
                next_reel_cursor = reel_cursor

        next_phase = "reels" if not exhausted else "done"
        return jsonify({
            "username": username,
            "session_user": session_user,
            "total_posts": profile.mediacount,
            "pic_included": pic_included,
            "items": items,
            "items_in_batch": done_count,
            "next_phase": next_phase,
            "cursor": None,
            "reel_cursor": next_reel_cursor,
            "reel_offset": reel_offset,
            "done": next_phase == "done" and not rate_limited,
            "rate_limited": rate_limited,
            "retry_after": retry_after,
            "error": rate_error,
            "warning": warning,
        }), (429 if rate_limited else 200)

    return jsonify({"done": True, "next_phase": "done", "items": []})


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
