#!/usr/bin/env bash
# Read every parameter under /phapluat/ from SSM (instance IAM role, no keys on disk) and
# write them as KEY=VALUE to a file in /run (tmpfs: RAM only, gone at shutdown).
#   /phapluat/OPENAI_API_KEY (SecureString) -> OPENAI_API_KEY=...
set -euo pipefail

PREFIX="${SSM_PREFIX:-/phapluat/}"
OUT="${ENV_FILE:-/run/phapluat/app.env}"
REGION="${AWS_REGION:-ap-southeast-1}"

install -d -m 700 "$(dirname "$OUT")"
umask 077
tmp="$(mktemp "$(dirname "$OUT")/.env.XXXXXX")"
aws ssm get-parameters-by-path --region "$REGION" --path "$PREFIX" --recursive \
    --with-decryption --query 'Parameters[].[Name,Value]' --output text |
  while IFS=$'\t' read -r name value; do
    printf '%s=%s\n' "${name#"$PREFIX"}" "$value"
  done > "$tmp"

count="$(wc -l < "$tmp")"
if [ "$count" -eq 0 ]; then
  rm -f "$tmp"
  echo "No parameters under $PREFIX in $REGION" >&2
  exit 1
fi
mv "$tmp" "$OUT"
echo "Wrote $count settings to $OUT (values not shown)"
