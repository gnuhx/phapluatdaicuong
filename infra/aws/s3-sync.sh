#!/usr/bin/env bash
# Keep the original uploaded files (data/raw) in S3 so they survive a new instance.
#   s3-sync.sh pull   at boot, before the containers start
#   s3-sync.sh push   every few minutes (systemd timer) and after uploads
#
# Deleted documents (D-030): the app appends their file names to data/raw/.deleted. Both
# commands first remove those objects from S3, so `pull` cannot bring a deleted file back.
# No `sync --delete`: a half-empty disk (failed pull, new instance) must never wipe S3.
# A file uploaded again under the same name is pushed again by the sync that follows.
set -euo pipefail

: "${S3_BUCKET:?set S3_BUCKET}"
APP_DIR="${APP_DIR:-/opt/phapluat}"
REGION="${AWS_REGION:-ap-southeast-1}"
LOCAL="$APP_DIR/data/raw"
REMOTE="s3://$S3_BUCKET/raw"
TOMB="$LOCAL/.deleted"
WORK="$LOCAL/.deleted.work"  # names taken but not yet removed (kept if aws fails)

apply_deletes() {
  if [ -s "$TOMB" ]; then
    # mv is atomic: the app keeps appending to a fresh .deleted meanwhile.
    mv "$TOMB" "$TOMB.$$" && cat "$TOMB.$$" >> "$WORK" && rm -f "$TOMB.$$"
  fi
  [ -s "$WORK" ] || return 0
  sort -u "$WORK" | while IFS= read -r name; do
    case "$name" in ''|*/*|.*) continue ;; esac  # plain file names only
    aws s3 rm --region "$REGION" --only-show-errors "$REMOTE/$name"
  done
  rm -f "$WORK"
}

mkdir -p "$LOCAL"
SKIP=(--exclude ".deleted*")
case "${1:-}" in
  pull) apply_deletes
        aws s3 sync --region "$REGION" --only-show-errors "${SKIP[@]}" "$REMOTE" "$LOCAL" ;;
  push) apply_deletes
        aws s3 sync --region "$REGION" --only-show-errors "${SKIP[@]}" "$LOCAL" "$REMOTE" ;;
  *) echo "usage: $0 pull|push" >&2; exit 2 ;;
esac
