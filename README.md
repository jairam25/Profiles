# iggrab — Instagram profile downloader

> Paste an Instagram profile link. Get the **whole profile**: posts, reels,
> stories, highlights, tagged posts, profile picture and metadata — in one
> command (or in your browser), organized in folders.

[![Deploy website](https://github.com/your-github-username/iggrab/actions/workflows/pages.yml/badge.svg)](https://github.com/your-github-username/iggrab/actions/workflows/pages.yml)
**🌐 Website: https://your-github-username.github.io/iggrab/**

**iggrab** is a friendly wrapper around the battle-tested
[instaloader](https://instaloader.github.io/) library. No flags to memorize:
the default is *everything*. Log in once, then archive any profile — your
own archive is the primary use case.

```bash
iggrab https://www.instagram.com/your_username/
iggrab web                    # same thing, but in the browser
```

That's it. Every item lands under `downloads/<username>/`, in this layout:

```
downloads/<username>/
├── <username>_profile_pic.jpg     # profile picture
├── <username>.json                # profile metadata (followers, bio, …)
├── posts/                         # all feed posts: photos, videos, carousels
│                                  #   + caption .txt + metadata .json per post
├── reels/                         # reels videos
├── stories/                       # active stories (the 24h ones!)
├── highlights/<title>/            # each highlight with its cover
└── tagged/                        # posts the profile is tagged in
```

## Why iggrab?

instaloader is powerful but its CLI exposes ~50 flags; the common task —
"mirror this profile completely" — needs a wall of them (`--profile-pic
--posts --reels --stories --highlights --tagged --no-metadata…`). iggrab
distills that into one command with sane defaults:

| instaloader invocation                               | iggrab invocation |
| ---------------------------------------------------- | ---------------- |
| `instaloader profile :posts :reels :stories…` (flags galore) | `iggrab profile` |

- **Paste-and-go**: accepts full URLs, `instagram.com/user/reels/` tab links,
  `@handles`, and bare usernames.
- **Browser UI too**: `iggrab web` gives the same power in a local web page —
  paste a link, watch live progress, browse and download the files.
- **One-time login**: `iggrab login` stores a reusable session file, so
  private-profile and story downloads work without re-typing passwords
  (2FA supported).
- **Safe re-runs**: already-downloaded items are skipped; interrupted
  downloads resume cleanly.
- **Readable output**: per-section file counts and sizes in the final report.
- **Honest errors**: pasting a post link (`/p/…`, `/reel/…`) tells you to
  open the profile page instead — not a cryptic stack trace.

## Installation

**From source** (any OS with Python ≥ 3.10):

```bash
git clone https://github.com/your-github-username/iggrab.git
cd iggrab
pip install .
```

**As a zip / tag on GitHub** the same thing works: download, unzip, `pip install .`

> **Python 3.10+ required.** Check with `python3 --version`.

## Quick start

### 1. Log in once (recommended)

Most complete content — stories, highlights, tagged — needs a logged-in
session. Log in **once**, the session is saved locally and reused:

```bash
$ iggrab login your_username
Logging in as your_username — password is hidden while typing.
Password: **********
Two-factor authentication code: 123456   # only if you have 2FA
Session saved to ~/.iggrab/session (logged in as 'your_username').
```

The session file (`~/.iggrab/session`) is created with `0600` permissions
and contains your login cookies — **never commit or share it**.

### 2. Download a profile

```bash
$ iggrab https://www.instagram.com/your_username/

✔ your_username — user id 12345678
  full name : Jane Doe
  bio       : photographer · coffee
  followers : 1200   following: 300   posts: 248   private: True
  saved to  : downloads/your_username
    profile_pic        1 files     12.3 KB
    metadata           1 files     45.1 KB
    posts            248 files    612.4 MB
    reels             30 files     1.2 GB
    stories           12 files     50.2 MB
    highlights        56 files    230.5 MB
    tagged            19 files     80.1 MB
    total            367 files     2.1 GB
```

You can also pass:

- a bare username: `iggrab natgeo`
- a handle: `iggrab @natgeo`
- a tab link: `iggrab instagram.com/natgeo/reels/`
- a custom output dir: `iggrab --out ~/ig-backup natgeo`
- section selection: `iggrab --skip stories,tagged natgeo` or `--posts-only`

### 3. Housekeeping

```bash
iggrab whoami     # which account the stored session belongs to
iggrab logout     # delete the session file
```

## Browser UI: `iggrab web`

Prefer clicking over typing? The same engine has a local web interface:

```bash
iggrab web
# iggrab 0.2.0 web UI → http://127.0.0.1:8820/?token=…
```

The terminal prints a URL with a token; open it and your browser lands on
the UI (the token is remembered, so later visits to `http://127.0.0.1:8820`
work too). The page has three cards:

1. **Paste a link** — any profile URL/handle plus chips to deselect sections
   (want everything but stories? tap the `stories` chip off). Press
   *Download everything* and a live log streams instaloader's progress into
   the page; a per-section results table appears at the end.
2. **Instagram login** — username, password and (if asked) the 2FA code,
   stored into the same session file the CLI uses. Log out with one click.
3. **Downloaded profiles** — everything on disk under the output dir: click a
   profile to browse its files section by section, grab single files, or
   download the whole profile as a ZIP.

Useful flags:

```bash
iggrab web --out ~/ig-backup        # download into another directory
iggrab web --web-port 9000          # different port (default 8820)
iggrab web --web-no-browser         # don't auto-open the browser
```

Notes:

- The server binds to **127.0.0.1 only** — nothing on your network can reach
  it. Keep it that way; the app can read your downloads and session file.
- The web UI and the CLI are interchangeable: log in via one, download via
  the other, same session file, same folders, same resume behavior.
- One download runs at a time (Instagram rate limits); a second click while
  one is running gets a gentle "already running" message.

## Where things go

| Content           | Path                                       |
| ----------------- | ------------------------------------------ |
| Profile picture   | `downloads/<user>/<user>_profile_pic.jpg`  |
| Profile metadata | `downloads/<user>/<user>.json`             |
| Feed posts        | `downloads/<user>/posts/`                  |
| Reels             | `downloads/<user>/reels/`                   |
| Stories (24h)     | `downloads/<user>/stories/`                |
| Highlights        | `downloads/<user>/highlights/<title>/`     |
| Tagged posts      | `downloads/<user>/tagged/`                 |

## Advanced usage

### Downloading your own profile

Works exactly the same — log in with your account, then run iggrab pointing
at your own profile URL. Being logged in also unlocks stories and highlights
of yourself. **Tip:** for your own account, log in with the account itself;
some content (e.g. your archived stories) is only visible to you.

### Downloading a private profile you follow

Private profiles are visible only to followers. Log in with an account that
follows the target profile, then run iggrab normally.

### Rate limits

Instagram throttles aggressive scraping. If you see `[retrying …]` waits or
a `429`-style refusal, wait a few minutes, then run the same command again —
resumability picks up where it left off. iggrab passes instaloader's default
rate controller through, which already spaces requests sensibly.

## Project website (GitHub Pages)

The repo ships a landing page in [`docs/`](docs/) and a workflow
(`.github/workflows/pages.yml`) that publishes it to GitHub Pages on every
push to `main`. After you push this repo to **your** GitHub account:

1. Repo → **Settings → Pages** → *Build and deployment → Source*:
   **GitHub Actions** (the `pages.yml` workflow appears as the provider).
2. Open **https://`<your-github-username>`.github.io/iggrab/** — live link,
   right beside the repo.
3. Replace the `your-github-username` placeholders in `README.md`
   (badge + website URL) and `docs/index.html` (GitHub buttons/links) with
   your actual username — they are marked with `your-github-username`.

The site shows the paste-a-link widget (browser-side link validation with
the engine's exact rules), what iggrab downloads, install instructions for
both the CLI and the local web UI, and screenshots of both. Note the widget
*validates* links only: Instagram's API sends no CORS headers, so no
remote web page — GitHub Pages included — can download profile data
directly; the downloading happens locally in `iggrab` / `iggrab web`.

### Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Redirected to login page` / `LoginRequiredException` | Instagram now requires a login for most profile scraping — run `iggrab login <username>` first (or card 2 in the web UI) |
| `ProfileNotExistsException` | Wrong username/link — check the profile exists |
| `PrivateProfileNotFollowedException` | Log in with an account that follows them |
| 429 / rate limits | Wait a few minutes, re-run same command |
| Missing stories | Stories are only visible logged-in |
| Web UI says "unauthorized" | Open the token-URL the terminal printed once; the cookie is stored afterwards |

> **Note on anonymous downloads:** Instagram has been progressively locking
> profile content behind a login. Expect most downloads to require a stored
> session (step 1 of the quick start). iggrab works fully once you've logged
> in; its architecture just treats the session as the normal path, not the
> exception.

## Development

```bash
git clone … && cd iggrab
pip install -e ".[dev]"
pytest          # unit tests, no network needed
ruff check .    # lint
```

## ⚠️ Legal & fair use

- Downloading other people's content does **not** transfer rights: respect
  copyright and Instagram's Terms of Use. This tool is intended for
  archiving/backup of **your own account** (the user's stated use case) and
  content you have rights to.
- Don't use it for harassment, stalking, or bulk data-mining other users.
- Use at your own risk; automation can violate Instagram's ToS and, in
  extreme cases, lead to account restrictions.

## Credits

- [instaloader](https://instaloader.github.io/) — the engine doing the actual
  downloading; iggrab is a UX-focused wrapper around it.
- [Flask](https://flask.palletsprojects.com/) — the local web UI server.
- [rich](https://rich.readthedocs.io/) — console output.

## License

[MIT](LICENSE). iggrab itself is a thin wrapper; instaloader (MIT) and
requests keep their own licenses.
