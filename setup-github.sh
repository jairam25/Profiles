#!/usr/bin/env bash
# setup-github.sh — push iggrab to YOUR GitHub account and print the live website link.
#
# Usage:   ./setup-github.sh <your-github-username>
# Example: ./setup-github.sh octocat
#
# What it does:
#   1. Replaces every "your-github-username" placeholder in README.md and
#      docs/index.html with your real username (badge, website URL, buttons).
#   2. Adds remote "origin" and pushes main to github.com/<you>/iggrab.
#   3. Tries to enable GitHub Pages with the actions/configure-pages API
#      (needs gh CLI + login; otherwise it prints the 20-second manual step).
#   4. Prints the live link: https://<you>.github.io/iggrab/
#
# Requirements: git, a GitHub account, and a personal access token (classic,
# "repo" scope) or SSH key — i.e. the same things any "git push" needs.
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "usage: $0 <your-github-username>" >&2; exit 1
fi
USER="$1"
[ -d .git ] || { echo "run this from the iggrab repo root"; exit 1; }

echo "==> 1/4 personalizing links for github.com/$USER ..."
sed -i.bak "s/your-github-username/$USER/g" README.md docs/index.html && rm -f README.md.bak docs/index.html.bak

echo "==> 2/4 committing ..."
git add README.md docs/index.html
git commit -m "personalize website links for github.com/$USER" || true

echo "==> 3/4 pushing to github.com/$USER/iggrab ..."
if ! git ls-remote origin HEAD >/dev/null 2>&1; then
  git remote remove origin >/dev/null 2>&1 || true
  git remote add origin "https://github.com/$USER/iggrab.git"
fi
git push -u origin main

echo "==> 4/4 enabling GitHub Pages ..."
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  gh api -X POST "repos/$USER/iggrab/pages" -f build_type=workflow >/dev/null 2>&1 \
    && echo "Pages enabled via API." \
    || echo "Could not enable Pages via API — do the manual step below."
else
  echo "gh CLI not available/logged in — do the manual step below (20 seconds)."
fi

cat <<EOF

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 ✅ Almost done — if Pages isn't on yet, do this once in the browser:

   github.com/$USER/iggrab → Settings → Pages
   → Build and deployment → Source: "GitHub Actions"

 The pages.yml workflow then deploys (~1 minute).

 🌐 LIVE LINK:  https://$USER.github.io/iggrab/
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
EOF
