#!/usr/bin/env bash
# EC2 user data (Ubuntu 24.04, ap-southeast-1). Paste into "Advanced details > User data"
# after editing the four values below. Runs once, as root, on first boot.
set -euxo pipefail

REPO_URL="https://github.com/gnuhx/phapluatdaicuong.git"   # private repo: see infra/aws/README.md
BRANCH="main"
S3_BUCKET="CHANGE-ME-phapluat-raw"
SITE_ADDRESS="CHANGE-ME.sslip.io"     # e.g. 13-229-10-20.sslip.io for Elastic IP 13.229.10.20
APP_DIR=/opt/phapluat
export AWS_REGION=ap-southeast-1

# Docker Engine + compose plugin, AWS CLI v2, git.
apt-get update
apt-get install -y ca-certificates curl git unzip
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release; echo "$VERSION_CODENAME") stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-$(uname -m).zip" -o /tmp/awscli.zip
unzip -q /tmp/awscli.zip -d /tmp && /tmp/aws/install && rm -rf /tmp/aws /tmp/awscli.zip

git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
install -d -o 1000 -g 1000 "$APP_DIR/data/raw" "$APP_DIR/.cache" "$APP_DIR/out"

cat > /etc/default/phapluat <<CONF
APP_DIR=$APP_DIR
S3_BUCKET=$S3_BUCKET
SITE_ADDRESS=$SITE_ADDRESS
AWS_REGION=$AWS_REGION
ENV_FILE=/run/phapluat/app.env
COMPOSE_FILES="-f compose.yaml -f infra/docker-compose.prod.yml -f infra/docker-compose.aws.yml"
CONF

cp "$APP_DIR"/infra/aws/systemd/*.service "$APP_DIR"/infra/aws/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now phapluat.service phapluat-s3-push.timer
