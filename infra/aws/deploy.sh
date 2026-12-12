#!/usr/bin/env bash
# Deploy one commit on the EC2 host, as root. GitHub Actions runs it through SSM Run Command
# (infra/aws/trigger-deploy.sh); by hand:  sudo /opt/phapluat/infra/aws/deploy.sh <commit-sha>
#
# Builds the new image while the old containers keep serving, then recreates them (a few
# seconds of downtime). If the app is not healthy afterwards, goes back to the previous commit
# and exits non-zero so the GitHub job turns red.
set -euo pipefail

SHA="${1:?usage: deploy.sh <commit-sha>}"
[[ "$SHA" =~ ^[0-9a-f]{7,40}$ ]] || { echo "not a commit sha: $SHA" >&2; exit 2; }

# APP_DIR, COMPOSE_FILES, ENV_FILE, AWS_REGION, S3_BUCKET, SITE_ADDRESS. Read it the way
# systemd's EnvironmentFile does (KEY=value, value may contain spaces), not with "source".
while IFS='=' read -r key value; do
  [[ "$key" =~ ^[A-Z_][A-Z0-9_]*$ ]] || continue
  value="${value%\"}"; value="${value#\"}"
  export "$key=$value"
done < "${PHAPLUAT_CONF:-/etc/default/phapluat}"
SYSTEMD_DIR="${SYSTEMD_DIR:-/etc/systemd/system}"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-300}"
cd "$APP_DIR"

# shellcheck disable=SC2086  # COMPOSE_FILES is "-f a -f b": split on purpose
compose() { docker compose $COMPOSE_FILES "$@"; }

app_healthy() {
  local deadline=$((SECONDS + HEALTH_TIMEOUT)) id status=none
  while ((SECONDS < deadline)); do
    id="$(compose ps -q app 2>/dev/null || true)"
    if [[ -n "$id" ]]; then
      status="$(docker inspect -f '{{.State.Health.Status}}' "$id" 2>/dev/null || echo none)"
      [[ "$status" == healthy ]] && return 0
    fi
    sleep 5
  done
  echo "app not healthy after ${HEALTH_TIMEOUT}s (last status: $status)" >&2
  return 1
}

# Explicit "|| return 1": set -e is ignored inside a function called from an if-condition.
switch_to() {
  echo "==> deploying $(git rev-parse --short "$1")"
  git checkout -q -B main "$1" || return 1
  install -m 644 infra/aws/systemd/*.service infra/aws/systemd/*.timer "$SYSTEMD_DIR"/ || return 1
  systemctl daemon-reload || return 1
  infra/aws/fetch-secrets.sh || return 1
  compose up -d --build --remove-orphans || return 1
  app_healthy
}

git fetch -q origin main
git merge-base --is-ancestor "$SHA" origin/main \
  || { echo "$SHA is not on origin/main, refusing" >&2; exit 1; }
git diff --quiet HEAD || { echo "local changes in $APP_DIR, refusing" >&2; exit 1; }
PREV="$(git rev-parse HEAD)"

if switch_to "$SHA"; then
  docker image prune -f >/dev/null || true  # 20 GB disk: drop the replaced image
  echo "==> ok: $(git log -1 --format='%h %s')"
  exit 0
fi

echo "==> deploy failed, rolling back to $(git rev-parse --short "$PREV")" >&2
if switch_to "$PREV"; then
  echo "==> rolled back" >&2
else
  echo "==> rollback failed too: check 'docker compose ps' on the host" >&2
fi
exit 1
