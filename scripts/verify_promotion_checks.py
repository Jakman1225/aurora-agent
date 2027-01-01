"""Enforce exact-revision checks before public distribution. This command never changes a deployment."""
import json
import os
import re
import subprocess
import sys
import time

# Keep this map explicit. Only completed push jobs for the selected revision count.
JOBS = {'aurora-agent-test.yml': {'test (3.11)', 'test (3.12)', 'test (3.13)'}}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


REQUIRED = {"test (3.11)", "test (3.12)", "test (3.13)"}


def protected_main(repo, revision, fetch):
    branch = fetch("branches/main")
    require(branch["commit"]["sha"] == revision, "superseded main revision")
    require(branch.get("protected") is True, "branch protection unavailable")
    checks = branch["protection"]["required_status_checks"]
    require(checks.get("enforcement_level") == "everyone"
            and REQUIRED.issubset(set(checks["contexts"])),
            "required checks must cover all writers")
    return branch


def check(repo, revision, fetch):
    require(repo == "Jakman1225/aurora-agent" and re.fullmatch("[0-9a-f]{40}", revision), "unknown revision")
    branch = protected_main(repo, revision, fetch)
    def query(filename):
        return f"actions/workflows/{filename}/runs?branch=main&event=push&head_sha={revision}&per_page=1"

    attempts = {}
    for filename, required in JOBS.items():
        runs = fetch(query(filename))
        if not runs["workflow_runs"]:
            return False
        latest = runs["workflow_runs"][0]
        require(latest["head_sha"] == revision and latest["head_branch"] == "main"
                and latest["head_repository"]["full_name"] == repo and latest["event"] == "push"
                and latest["path"] == ".github/workflows/" + filename, "unexpected source")
        if latest["status"] != "completed":
            return False
        require(latest["conclusion"] == "success", "failed prerequisite workflow")
        attempts[filename] = latest["id"], latest["run_attempt"]
        result = fetch(f"actions/runs/{int(latest['id'])}/attempts/{int(latest['run_attempt'])}/jobs?per_page=100")
        jobs = result["jobs"]
        require(result["total_count"] == len(jobs) == len(required)
                and {j["name"] for j in jobs} == required, "missing or unexpected job")
        for job in jobs:
            require(job["head_sha"] == revision and job["status"] == "completed"
                    and job["conclusion"] == "success", "incomplete or unsuccessful job")
    # A rerun can supersede an earlier successful attempt on the same SHA.
    for filename, attempt in attempts.items():
        latest = fetch(query(filename))["workflow_runs"][0]
        require((latest["id"], latest["run_attempt"]) == attempt and
                latest["status"] == "completed" and latest["conclusion"] == "success",
                "check attempt changed during verification")
    fresh = protected_main(repo, revision, fetch)
    require(fresh["protection"] == branch["protection"], "branch protection changed")
    return True


def verify_tag(revision, ref, fetch):
    require(re.fullmatch(r"refs/tags/v[0-9]+(?:[.][0-9]+){2}(?:[a-z]+[0-9]+)?", ref),
            "expected a version tag")
    target = fetch("git/" + ref.replace("refs/", "ref/", 1))["object"]
    if target["type"] == "tag":
        require(re.fullmatch("[0-9a-f]{40}", target["sha"]), "invalid annotated tag")
        target = fetch("git/tags/" + target["sha"])["object"]
    require(target["type"] == "commit" and target["sha"] == revision, "release tag changed")


def main():
    repo, revision = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]
    require(os.environ["GITHUB_REF"].startswith("refs/tags/v"), "release tag required")

    def fetch(path):
        return json.loads(subprocess.check_output(
            ["gh", "api", f"repos/{repo}/{path}"], timeout=25, stderr=subprocess.DEVNULL
        ))

    require(os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch", "manual distribution only")
    for _ in range(60):
        if check(repo, revision, fetch):
            verify_tag(revision, os.environ["GITHUB_REF"], fetch)
            print("Protected source and required checks verified at", revision)
            return
        time.sleep(20)
    raise ValueError("timed out waiting for required checks")


if __name__ == "__main__":
    try:
        main()
    except (IndexError, KeyError, ValueError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"Deployment eligibility could not be established ({type(error).__name__})")
