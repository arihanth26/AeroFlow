#!/bin/bash
# Build the website and publish it to the gh-pages branch, which GitHub Pages serves.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd web && npm ci --silent && npm test && npm run build)
for f in index.html report.pdf data/results.json data/economic_impact.json data/phase2.json data/scenarios/atl.json; do test -s "web/dist/$f"; done
tmp=$(mktemp -d); trap 'git worktree remove --force "$tmp" 2>/dev/null || true' EXIT
git fetch -q origin +gh-pages:refs/remotes/origin/gh-pages
git worktree add -q --detach "$tmp" origin/gh-pages
find "$tmp" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp -r web/dist/. "$tmp/"; touch "$tmp/.nojekyll"
cd "$tmp"; git add -A
git diff --cached --quiet && { echo "Website already up to date."; exit 0; }
git commit -qm "Publish website"; git push -q origin HEAD:gh-pages
echo "Published. GitHub Pages updates within a few minutes."
