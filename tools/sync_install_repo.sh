#!/bin/sh
# Copy the public files (install file, guide, version, changelog, news, sync script) into the public repository
# Hana-cai-dat next to this one, then commit there. The code repository stays private (owner, 2026-12-31).
# Run after each new version:  sh tools/sync_install_repo.sh
set -e
SRC=$(cd "$(dirname "$0")/.." && pwd)
DST=${1:-"$SRC/../Hana-cai-dat"}
[ -d "$DST/.git" ] || { echo "Missing $DST (git clone of lehuy4852/Hana-cai-dat)"; exit 1; }
for f in hana-hostinger.yml HUONG-DAN-CAI-HANA.md VERSION CHANGELOG.md CHANGELOG.en.md ANNOUNCEMENTS.json; do
  cp "$SRC/$f" "$DST/$f"
done
mkdir -p "$DST/tools/javis-sync"
cp "$SRC/tools/javis-sync/javis_sync.py" "$DST/tools/javis-sync/javis_sync.py"
cd "$DST"
git add -A
git diff --cached --quiet && { echo "Hana-cai-dat already up to date"; exit 0; }
git commit -q -m "Hana $(cat VERSION)"
echo "Hana-cai-dat: committed Hana $(cat VERSION), push it with GitHub Desktop"
