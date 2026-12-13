# Changelog

## 0.2.1 — 2026-12-13

Project website: this repo is now a GitHub Pages site.

- `docs/` landing page — hero, live link-validator widget (browser-side JS
  implementing the exact rules of `iggrab.urls.parse_profile_ref`), "what you
  get" grid, install instructions for CLI and `iggrab web`, and real
  screenshots of the web UI. Fully responsive, no build step.
- `.github/workflows/pages.yml` — deploys `docs/` to GitHub Pages on every
  push to `main` (Settings → Pages → Source: GitHub Actions).
- README: website badge + URL, "Project website" section with setup steps.

## 0.2.0 — 2026-12-13

The browser release: everything the CLI does, plus a local web UI.

- **`iggrab web`** — local browser UI (Flask, loopback-only, default port
  8820): paste a profile link, toggle sections with chips, watch live
  progress, then browse the downloaded files and grab them or a whole-profile
  ZIP. Terminal prints a token-URL on startup; the browser stores it as a
  cookie, so foreign pages cannot drive the local server.
- **Web login** — username/password (+2FA) in the browser, stored into the
  same session file as the CLI; log out with one click.
- One background download at a time (409 + message if one is already
  running); instaloader output is streamed live into the page log.
- CLI: `--web-host`, `--web-port`, `--web-no-browser` flags for `iggrab web`.
- Login failures (bad password, `feedback_required`, rate limits) now
  return a clean 401 JSON instead of an HTTP 500.
- 18 new offline endpoint tests (auth, job lifecycle, browse, ZIP, path
  traversal, concurrent-run guard) — 88 total, all offline.

## 0.1.0 — 2026-12-13

Initial release.

- Paste-and-go profile downloads: full URL, tab link, `@handle`, bare username.
- Sections: profile pic, metadata, posts, reels, stories, highlights, tagged.
- One-time login (`iggrab login`) with 2FA support, reusable session file.
- Section selection: `--posts-only`, `--skip stories,tagged`, `--out DIR`.
- Re-run safety: existing files are skipped, interrupted runs resume.
- Per-section file counts and sizes in the summary report.
