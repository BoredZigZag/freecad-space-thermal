# SPDX-License-Identifier: MIT OR Apache-2.0
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_github
from check_workflows import validate_public_workflow


class ValidationBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.job = {"runs-on": "windows-2022"}
        self.workflow = {"on": {"pull_request": {}, "push": {}}, "permissions": {"contents": "read"},
                         "jobs": {"test": self.job}}

    def test_closed_boundary_and_privileged_trigger_rejection(self):
        validate_public_workflow(self.workflow)
        for trigger in ("pull_request_target", "workflow_run", "repository_dispatch"):
            with self.subTest(trigger=trigger), self.assertRaises(AssertionError):
                validate_public_workflow({**self.workflow, "on": {trigger: {}}})
        for runner in ("self-hosted", ["self-hosted", "Windows"], "${{ inputs.runner }}"):
            self.job["runs-on"] = runner
            with self.subTest(runner=runner), self.assertRaises(AssertionError):
                validate_public_workflow(self.workflow)

    def test_guard_bypass_policy_activation_and_write_permissions_rejected(self):
        self.job.update({"runs-on": "${{ matrix.os }}", "strategy": {"matrix": {"os": ["windows-2022"]}}})
        validate_public_workflow(self.workflow)
        for target in (self.workflow, self.job):
            with patch.dict(target, permissions={"contents": "write"}), self.assertRaises(AssertionError):
                validate_public_workflow(self.workflow)
        matrix = self.job["strategy"]["matrix"]
        for os in ("self-hosted", "ubuntu-24.04"):
            with patch.dict(matrix, include=[{"os": os}]), self.assertRaises(AssertionError):
                validate_public_workflow(self.workflow)

    def test_settings_check_uses_only_source_repository_and_requires_runner_inventory(self):
        root = check_github.ROOT
        config = json.loads((root / "ci/github.json").read_bytes())
        prefix = "repos/" + config["repository"]
        responses = {
            "": {"full_name": config["repository"], "visibility": "public", "has_issues": True,
                 "default_branch": "main"},
            "/branches/main/protection": {
                "required_status_checks": {"contexts": config["required_checks"], "strict": True},
                "enforce_admins": {"enabled": True}, "required_pull_request_reviews": {}},
            "/actions/permissions/workflow": {"default_workflow_permissions": "read",
                                              "can_approve_pull_request_reviews": False},
            "/actions/permissions": {"enabled": True, "allowed_actions": "selected"},
            "/rulesets": [{"name": "Protect release branches", "enforcement": "active"}],
            "/issues?state=all&per_page=100": [{}] * config["work_package_count"],
        }

        def request(endpoint):
            self.assertTrue(endpoint.startswith(prefix + "/") or endpoint == prefix)
            return responses[endpoint[len(prefix):]]

        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "settings.json"
            with (patch.object(check_github, "request", side_effect=request),
                  patch.object(check_github, "project_snapshot"), patch.object(check_github, "assess_project", return_value=[]),
                  patch.object(sys, "argv", ["check_github.py", "--output", str(output)]), redirect_stdout(StringIO())):
                for inventory, expected in (({"total_count": 0}, 0), ({"total_count": 1}, 1), (None, 1), ({}, 1)):
                    responses["/actions/runners"] = inventory
                    with self.subTest(inventory=inventory):
                        self.assertEqual(check_github.main(), expected)
                        report = json.loads(output.read_bytes())
                        self.assertEqual(report["status"], "blocked" if expected else "passed")
