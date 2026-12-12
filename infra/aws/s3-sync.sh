#!/usr/bin/env bash
# Keep the original uploaded files (data/raw) in S3 so they survive a new instance.
#   s3-sync.sh pull   at boot, before the containers start
#   s3-sync.sh push   every few minutes (systemd timer) and after uploads
set -euo pipefail

: "${S3_BUCKET:?set S3_BUCKET}"
APP_DIR="${APP_DIR:-/opt/phapluat}"
REGION="${AWS_REGION:-ap-southeast-1}"
LOCAL="$APP_DIR/data/raw"
REMOTE="s3://$S3_BUCKET/raw"

mkdir -p "$LOCAL"
case "${1:-}" in
  pull) aws s3 sync --region "$REGION" --only-show-errors "$REMOTE" "$LOCAL" ;;
  push) aws s3 sync --region "$REGION" --only-show-errors "$LOCAL" "$REMOTE" ;;
  *) echo "usage: $0 pull|push" >&2; exit 2 ;;
esac
