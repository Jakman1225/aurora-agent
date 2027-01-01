"""Offline contract checks for release eligibility."""
from copy import deepcopy
import unittest
from pathlib import Path

from verify_promotion_checks import JOBS, check, verify_tag

REPO = "Jakman1225/aurora-agent"
REVISION = "a" * 40


class Eligibility(unittest.TestCase):
    def setUp(self):
        self.branch = dict(commit=dict(sha=REVISION), protected=True,
                           protection=dict(required_status_checks=dict(
                               enforcement_level="everyone", contexts=["test (3.11)", "test (3.12)", "test (3.13)"])))
        self.state = {}
        for i, (name, jobs) in enumerate(JOBS.items(), 1):
            self.state[name] = dict(id=i, run_attempt=1, head_sha=REVISION, head_branch="main",
                                    head_repository=dict(full_name=REPO), event="push",
                                    path=".github/workflows/" + name, status="completed", conclusion="success")
            self.state[i] = [dict(name=job, status="completed", conclusion="success",
                                  head_sha=REVISION) for job in jobs]

    def fetch(self, path):
        if path == "branches/main":
            return deepcopy(self.branch)
        if path.startswith("actions/workflows/"):
            return dict(workflow_runs=[self.state[path.split("/")[2].split("?")[0]]])
        data = self.state[int(path.split("/")[2])]
        return dict(total_count=len(data), jobs=data)

    def test_moved_tag_and_annotated_tag(self):
        def fetch(path):
            if path == "git/ref/tags/v1.2.3":
                return {"object": {"type": "tag", "sha": "c" * 40}}
            self.assertEqual(path, "git/tags/" + "c" * 40)
            return {"object": {"type": "commit", "sha": REVISION}}
        verify_tag(REVISION, "refs/tags/v1.2.3", fetch)
        with self.assertRaises(ValueError):
            verify_tag("d" * 40, "refs/tags/v1.2.3", fetch)
        with self.assertRaises(ValueError):
            verify_tag(REVISION, "refs/heads/main", fetch)

    def test_distribution_depends_on_completed_recheck(self):
        workflows = Path(__file__).resolve().parents[1] / ".github/workflows"
        for index, build in [("testpypi", "build"), ("publish", "build-and-attest")]:
            text = (workflows / f"aurora-agent-{index}.yml").read_text()
            recheck, publish = text.split("  recheck:\n")[1].split("  publish:\n")
            self.assertIn(f"    needs: {build}\n", recheck)
            self.assertIn("verify_promotion_checks.py", recheck)
            self.assertIn("recheck", publish.split("runs-on:")[0])

    def test_all_required(self):
        self.assertTrue(check(REPO, REVISION, self.fetch))
        self.state[1].pop()
        with self.assertRaises(ValueError):
            check(REPO, REVISION, self.fetch)

    def test_only_current_success(self):
        for result in ("skipped", "failure", "neutral", "cancelled", None):
            self.state[1][0]["conclusion"] = result
            with self.assertRaises(ValueError):
                check(REPO, REVISION, self.fetch)

    def test_branch_protection_is_required(self):
        self.branch["protected"] = False
        with self.assertRaises(ValueError):
            check(REPO, REVISION, self.fetch)

    def test_regression_after_read(self):
        def rerun(path):
            data = self.fetch(path)
            if "/attempts/" in path:
                self.state["aurora-agent-test.yml"]["run_attempt"] += 1
            return data
        with self.assertRaises(ValueError):
            check(REPO, REVISION, rerun)

    def test_missing_context_or_admin_bypass(self):
        config = self.branch["protection"]["required_status_checks"]
        config["enforcement_level"] = "non_admins"
        with self.assertRaises(ValueError):
            check(REPO, REVISION, self.fetch)
        config["enforcement_level"] = "everyone"
        config["contexts"].pop()
        with self.assertRaises(ValueError):
            check(REPO, REVISION, self.fetch)

    def test_superseded_or_untrusted(self):
        self.state["aurora-agent-test.yml"]["head_sha"] = "b" * 40
        with self.assertRaises(ValueError):
            check(REPO, REVISION, self.fetch)

    def test_pending_is_not_eligible(self):
        self.state["aurora-agent-test.yml"]["status"] = "in_progress"
        self.assertFalse(check(REPO, REVISION, self.fetch))


if __name__ == "__main__":
    unittest.main()
