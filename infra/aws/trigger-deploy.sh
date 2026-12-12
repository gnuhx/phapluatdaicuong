#!/usr/bin/env bash
# Runs on the GitHub runner (needs AWS credentials from OIDC): ask the EC2 host to deploy one
# commit through SSM Run Command, wait for it to finish, print what the host printed.
#   INSTANCE_ID=i-0123... infra/aws/trigger-deploy.sh <commit-sha>
set -euo pipefail

SHA="${1:?usage: trigger-deploy.sh <commit-sha>}"
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "not a full commit sha: $SHA" >&2; exit 2; }
: "${INSTANCE_ID:?set INSTANCE_ID}"
APP_DIR="${APP_DIR:-/opt/phapluat}"
WAIT_SECONDS="${WAIT_SECONDS:-1500}"

# The host runs deploy.sh as it is in the commit being deployed (so a fix to the script applies
# at once), from a temp file rather than stdin: docker compose would swallow a piped script.
remote="set -eu; git -C $APP_DIR fetch -q origin main; f=\$(mktemp); \
git -C $APP_DIR show $SHA:infra/aws/deploy.sh > \$f; bash \$f $SHA; rc=\$?; rm -f \$f; exit \$rc"
params="$(jq -n --arg c "$remote" '{commands: [$c], executionTimeout: ["1800"]}')"

id="$(aws ssm send-command --instance-ids "$INSTANCE_ID" --document-name AWS-RunShellScript \
  --comment "deploy ${SHA:0:7}" --parameters "$params" --query Command.CommandId --output text)"
echo "SSM command $id on $INSTANCE_ID"

status=Pending
deadline=$((SECONDS + WAIT_SECONDS))
while ((SECONDS < deadline)); do
  sleep 10
  # Right after send-command the invocation may not exist yet: treat that as Pending.
  status="$(aws ssm get-command-invocation --command-id "$id" --instance-id "$INSTANCE_ID" \
    --query Status --output text 2>/dev/null || echo Pending)"
  case "$status" in Pending | InProgress | Delayed) echo "  ... $status" ;; *) break ;; esac
done

aws ssm get-command-invocation --command-id "$id" --instance-id "$INSTANCE_ID" \
  --query '[StandardOutputContent, StandardErrorContent]' --output text || true
echo "status: $status"
[[ "$status" == Success ]]
