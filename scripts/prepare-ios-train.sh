#!/bin/sh
# Produce an iOS-only commit on the signing host's lineage, without switching
# this checkout, including development history or touching the host workflows.
set -eu
cd "$(git rev-parse --show-toplevel)"
topic=${1:?Usage: scripts/prepare-ios-train.sh TOPIC SIGNING_REMOTE}
remote=${2:?Specify the signing remote}
branch="train/$topic"
git check-ref-format --branch "$branch" >/dev/null
git fetch --no-tags "$remote" main
base=$(git rev-parse FETCH_HEAD)
git cat-file -e "$base:.gitea/workflows/typecheck.yml"
git cat-file -e "$base:.gitea/workflows/lasernotes.yml"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/index" "$tmp/index.lock"; rmdir "$tmp"' EXIT
export GIT_INDEX_FILE="$tmp/index"
git read-tree "$base"
git restore --staged --source=HEAD -- LaserNotes LaserNotesWidget LaserNotes.xcodeproj Shared tools/genproj.py
git diff --cached --check "$base"
if git diff --cached --quiet "$base"; then
    echo "The signing host already has these iOS sources."
    exit 0
fi
tree=$(git write-tree)
export GIT_AUTHOR_NAME=LaserNotes GIT_COMMITTER_NAME=LaserNotes
export GIT_AUTHOR_EMAIL=development@lasernotes.invalid GIT_COMMITTER_EMAIL=development@lasernotes.invalid
commit=$(git commit-tree "$tree" -p "$base" -m "$(git log -1 --format=%s HEAD)" -m "Source revision $(git rev-parse HEAD)")
git branch "$branch" "$commit"
git diff --stat "$base" "$commit"
echo "Review git diff $base $branch before running git push $remote $branch"
