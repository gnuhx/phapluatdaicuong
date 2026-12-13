"""CI/CD files: the workflow gates deploy on tests, IAM is scoped, deploy.sh rolls back.

deploy.sh runs for real against a throwaway git "origin", with fake docker/systemctl/aws on PATH.
"""

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

from src.infrastructure.settings import ROOT

AWS = ROOT / "infra" / "aws"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def test_workflow_deploys_only_after_tests_on_main():
    wf = yaml.safe_load(WORKFLOW.read_text())
    on = wf[True]  # YAML 1.1 reads the key "on" as a boolean
    assert on["push"]["branches"] == ["main"] and "pull_request" in on
    deploy = wf["jobs"]["deploy"]
    assert deploy["needs"] == "test"
    assert "refs/heads/main" in deploy["if"] and "pull_request" in deploy["if"]
    assert deploy["permissions"]["id-token"] == "write"
    assert deploy["concurrency"]["cancel-in-progress"] is False
    assert deploy["environment"]["name"] == "production"
    test_steps = " ".join(s.get("run", "") for s in wf["jobs"]["test"]["steps"])
    assert "ruff check ." in test_steps and "pytest -q" in test_steps


def test_github_role_is_scoped():
    trust = json.loads((AWS / "github-deploy-trust.json").read_text())
    cond = trust["Statement"][0]["Condition"]["StringEquals"]
    # The deploy job uses environment "production", so that is what the OIDC token's sub says.
    assert cond["token.actions.githubusercontent.com:sub"].endswith(":environment:production")
    policy = json.loads((AWS / "github-deploy-policy.json").read_text())
    send = next(s for s in policy["Statement"] if s["Action"] == "ssm:SendCommand")
    assert all("*" not in r for r in send["Resource"])
    assert any(r.endswith("document/AWS-RunShellScript") for r in send["Resource"])


def _exe(path: Path, body: str) -> None:
    path.write_text("#!/bin/bash\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _git(cwd: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    )
    return out.stdout.strip()


@pytest.fixture
def host(tmp_path):
    """An 'origin' with commits good -> bad -> good2, and a host clone sitting on the first."""
    if not shutil.which("git"):
        pytest.skip("git not installed")
    src = tmp_path / "src"
    (src / "infra" / "aws").mkdir(parents=True)
    shutil.copytree(AWS / "systemd", src / "infra" / "aws" / "systemd")
    for name in ("deploy.sh", "fetch-secrets.sh"):
        shutil.copy2(AWS / name, src / "infra" / "aws" / name)
    _git(tmp_path, "init", "-q", "-b", "main", str(src))
    _git(src, "add", ".")
    _git(src, "commit", "-qm", "good")
    _git(tmp_path, "clone", "-q", "--bare", str(src), "origin.git")
    _git(tmp_path, "clone", "-q", "origin.git", "app")
    _git(src, "remote", "add", "origin", str(tmp_path / "origin.git"))
    (src / "BAD").touch()  # the fake docker reports "unhealthy" while this file is checked out
    _git(src, "add", "BAD")
    _git(src, "commit", "-qm", "bad")
    bad = _git(src, "rev-parse", "HEAD")
    _git(src, "rm", "-q", "BAD")
    _git(src, "commit", "-qm", "good2")
    good2 = _git(src, "rev-parse", "HEAD")
    _git(src, "push", "-q", "origin", "main")

    app, bin_ = tmp_path / "app", tmp_path / "bin"
    bin_.mkdir()
    _exe(bin_ / "docker", f"""echo "docker $*" >> {tmp_path}/log
case "$*" in
  *"ps -q app"*) echo cid ;;
  inspect*) [ -e {app}/BAD ] && echo unhealthy || echo healthy ;;
esac
""")
    _exe(bin_ / "systemctl", "exit 0\n")
    _exe(bin_ / "sleep", "exit 0\n")
    _exe(bin_ / "aws", "printf '/phapluat/OPENAI_API_KEY\\tsk-fake\\n'\n")
    conf = tmp_path / "phapluat.conf"
    conf.write_text(
        f'APP_DIR={app}\nCOMPOSE_FILES="-f compose.yaml -f infra/docker-compose.prod.yml"\n'
        f"ENV_FILE={tmp_path}/run/app.env\nAWS_REGION=ap-southeast-1\n"
    )
    (tmp_path / "units").mkdir()
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "PHAPLUAT_CONF": str(conf),
           "SYSTEMD_DIR": str(tmp_path / "units"), "HEALTH_TIMEOUT": "1"}

    def deploy(sha: str) -> tuple[int, str]:
        rc = subprocess.run(["bash", str(AWS / "deploy.sh"), sha], env=env,
                            capture_output=True, text=True).returncode
        return rc, _git(app, "log", "-1", "--format=%s")

    return deploy, bad, good2, tmp_path


def test_deploy_rolls_back_when_unhealthy_then_deploys_good(host):
    deploy, bad, good2, tmp = host
    assert deploy(bad) == (1, "good")  # unhealthy -> back on the previous commit
    assert deploy(good2) == (0, "good2")
    log = (tmp / "log").read_text()
    assert "docker compose -f compose.yaml -f infra/docker-compose.prod.yml up -d --build" in log
    assert (tmp / "run" / "app.env").stat().st_mode & 0o777 == 0o600
    assert (tmp / "units" / "phapluat.service").exists()


def test_deploy_refuses_unknown_or_malformed_sha(host):
    deploy, *_ = host
    assert deploy("deadbeef") == (1, "good")
    assert deploy("x;id")[0] == 2


# ---- s3-sync.sh: deleted documents must not come back from S3 (D-030) ------------------

FAKE_AWS = r'''
# Fake AWS CLI over a local folder: s3://bucket/raw/<name> -> $FAKE_S3/<name>
[ -n "${AWS_FAIL:-}" ] && exit 1
echo "$*" >> "$FAKE_S3.log"
args=(); for a in "$@"; do
  if [ -n "${skip:-}" ]; then skip=; continue; fi
  case "$a" in --region|--exclude) skip=1;; --*) ;; *) args+=("$a");; esac
done
to_dir() { case "$1" in s3://*) echo "$FAKE_S3/${1#s3://*/raw}";; *) echo "$1";; esac; }
case "${args[1]}" in
  rm) rm -f "$(to_dir "${args[2]}")" ;;
  sync) src=$(to_dir "${args[2]}"); dst=$(to_dir "${args[3]}"); mkdir -p "$dst"
        for f in "$src"/*; do if [ -f "$f" ]; then cp "$f" "$dst/"; fi; done ;;
esac
'''


@pytest.fixture
def s3(tmp_path):
    from src.infrastructure.documents.ocr import OcrEngine
    from src.infrastructure.documents.source_files import LocalSourceFiles

    bin_dir, bucket, app = tmp_path / "bin", tmp_path / "bucket", tmp_path / "app"
    bin_dir.mkdir()
    _exe(bin_dir / "aws", FAKE_AWS)
    (app / "data" / "raw").mkdir(parents=True)
    bucket.mkdir()
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "S3_BUCKET": "b",
           "APP_DIR": str(app), "FAKE_S3": str(bucket)}

    def run(cmd, **extra):
        return subprocess.run(["bash", str(AWS / "s3-sync.sh"), cmd], env={**env, **extra},
                              capture_output=True, text=True)

    files = LocalSourceFiles(app / "data" / "raw", OcrEngine(tmp_path, tmp_path / "ocr"))
    return run, app / "data" / "raw", bucket, files


def test_deleted_file_is_removed_from_s3_and_not_pulled_back(s3):
    run, raw, bucket, files = s3
    for name in ("a.txt", "b.txt"):
        (raw / name).write_text(name)
    assert run("push").returncode == 0
    assert sorted(p.name for p in bucket.iterdir()) == ["a.txt", "b.txt"]

    files.delete("a.txt")  # what the app does
    assert run("push").returncode == 0
    assert sorted(p.name for p in bucket.iterdir()) == ["b.txt"]
    assert not (raw / ".deleted").exists()  # handled, and never uploaded

    for f in raw.iterdir():  # a brand-new instance
        f.unlink()
    assert run("pull").returncode == 0
    assert sorted(p.name for p in raw.iterdir()) == ["b.txt"]


def test_pull_at_boot_applies_deletes_not_yet_pushed(s3):
    run, raw, bucket, files = s3
    (bucket / "a.txt").write_text("a")
    files.delete("a.txt")  # deleted, then the machine restarted before the 5-minute push
    assert run("pull").returncode == 0
    assert not (raw / "a.txt").exists() and not (bucket / "a.txt").exists()


def test_failed_s3_delete_is_retried_next_time(s3):
    run, raw, bucket, files = s3
    (bucket / "a.txt").write_text("a")
    files.delete("a.txt")
    assert run("push", AWS_FAIL="1").returncode != 0
    assert (bucket / "a.txt").exists() and (raw / ".deleted.work").exists()
    assert run("push").returncode == 0
    assert not (bucket / "a.txt").exists() and not (raw / ".deleted.work").exists()
