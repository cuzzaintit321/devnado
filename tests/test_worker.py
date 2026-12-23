import contextlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

with patch.dict(
    os.environ,
    {
        "GITHUB_OWNER": "example",
        "GITHUB_TOKEN": "test",
        "OPENAI_API_KEY": "test",
        "AI_MODEL": "test",
        "REPOSITORIES": "sandbox",
    },
):
    import worker


class BudgetTests(unittest.TestCase):
    def test_complete_maintenance_cycle(self):
        revision = "a" * 40
        pr = {"html_url": "https://example.invalid/pr"}

        def git(args, cwd=None, env=None):
            if args[1] == "clone":
                self.assertIn("--", args)
                Path(args[-1], "main.py").write_text("def answer():\n return 0\n")
            elif args[1] == "rev-parse":
                return revision
            elif args[1] == "ls-files":
                return "main.py\0"
            elif args[1:] == ["diff", "--numstat"]:
                return "1\t1\tmain.py"
            elif args[1:] == ["diff", "--stat"]:
                return "main.py | 2"
            elif args[1] == "commit" or "commit" in args:
                self.assertIn("return 42", Path(cwd, "main.py").read_text())
            elif args[1] == "push":
                self.assertIn("--", args)
            return ""

        def github(path, data=None):
            if data is not None:
                self.assertTrue(data["draft"])
                return pr
            if "/pulls?" in path:
                return []
            return {"default_branch": "main", "archived": False, "fork": False, "private": False}

        response = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "summary": "Fix answer",
                                "edits": [
                                    {"path": "main.py", "old": "return 0", "new": "return 42"}
                                ],
                            }
                        )
                    }
                }
            ]
        }
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.multiple(worker, DB=str(Path(tmp, "jobs.db")), DRY_RUN=False, OWNER="example"),
            patch.object(worker, "run", side_effect=git) as commands,
            patch.object(worker, "gh", side_effect=github),
            patch.object(worker, "api", return_value=response),
            patch.object(worker, "base_is_current", return_value=True),
            patch.object(worker, "github_token", return_value="mock"),
            patch.object(worker, "log"),
        ):
            worker.work("sandbox")
            self.assertTrue(worker.reviewed("sandbox", revision))
            self.assertTrue(
                any(c.args[0][:3] == ["git", "push", "--"] for c in commands.call_args_list)
            )

    def test_dry_run_preserves_unreviewed_state(self):
        revision = "b" * 40

        def git(args, cwd=None, env=None):
            if args[1] == "clone":
                Path(args[-1], "main.py").write_text("def answer():\n    return 0\n")
            elif args[1] == "rev-parse":
                return revision
            elif args[1] == "ls-files":
                return "main.py\0"
            elif args[1:] == ["diff", "--numstat"]:
                return "1\t1\tmain.py"
            elif args[1:] == ["diff", "--stat"]:
                return "main.py | 2"
            return ""

        def github(path, data=None):
            if "/pulls?" in path:
                return []
            return {"default_branch": "main", "archived": False, "fork": False, "private": False}

        response = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "summary": "Fix answer",
                                "edits": [
                                    {"path": "main.py", "old": "return 0", "new": "return 42"}
                                ],
                            }
                        )
                    }
                }
            ]
        }
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.multiple(worker, DB=str(Path(tmp, "jobs.db")), DRY_RUN=True, OWNER="example"),
            patch.object(worker, "run", side_effect=git) as commands,
            patch.object(worker, "gh", side_effect=github),
            patch.object(worker, "api", return_value=response),
            patch.object(worker, "github_token", return_value="mock"),
            patch.object(worker, "log") as log,
        ):
            worker.work("sandbox")
            self.assertFalse(worker.reviewed("sandbox", revision))
            self.assertEqual(log.call_args.args[1], "dry_run")
            self.assertFalse(
                any(c.args[0][:2] == ["git", "push"] for c in commands.call_args_list)
            )

    def test_protected_source_paths(self):
        for name in (
            ".github/scripts/build.py",
            "ci/test.py",
            "infra/main.py",
            "terraform/main.py",
            ".devcontainer/post.py",
            "setup.py",
            "src/conftest.py",
            "src/private.py",
        ):
            self.assertFalse(worker.eligible_source(name), name)
        self.assertTrue(worker.eligible_source("src/main.py"))

    def test_remote_commit_reconciliation(self):
        with patch.object(worker, "gh", return_value={"object": {"sha": "a" * 40}}):
            self.assertTrue(
                worker.remote_commit_matches("example/sandbox", "devnado/test", "a" * 40)
            )
            self.assertFalse(
                worker.remote_commit_matches("example/sandbox", "devnado/test", "b" * 40)
            )
            self.assertFalse(
                worker.remote_commit_matches("example/sandbox", "devnado/test", "invalid")
            )
        with (
            patch.object(worker, "gh", side_effect=TimeoutError),
            self.assertRaises(TimeoutError),
        ):
            worker.remote_commit_matches("example/sandbox", "devnado/test", "a" * 40)

    def test_proposal_recovery(self):
        pr = {
            "head": {"ref": "devnado/test", "repo": {"full_name": "example/sandbox"}},
            "html_url": "https://example.invalid/pr",
        }
        args = ("example/sandbox", "sandbox", "devnado/test", "main", "fix")
        with patch.object(worker, "gh", side_effect=[TimeoutError(), [pr]]):
            self.assertEqual(worker.create_proposal(*args), pr)
        with (
            patch.object(worker, "gh", side_effect=[TimeoutError(), []]),
            patch.object(worker, "log") as log,
        ):
            self.assertIsNone(worker.create_proposal(*args))
            self.assertEqual(log.call_args.args[1], "proposal_recovery_required")
        with patch.object(worker, "gh", return_value=pr) as gh:
            self.assertEqual(worker.create_proposal(*args), pr)
            self.assertTrue(gh.call_args.args[1]["draft"])

    def test_required_check_provider(self):
        check = {"name": "unit", "status": "completed", "conclusion": "success", "app": {"id": 123}}
        self.assertEqual(worker.required_check_state([check], {"unit@123"}), "checks_passed")
        self.assertEqual(worker.required_check_state([check], {"unit@456"}), "checks_missing")
        with self.assertRaises(ValueError):
            worker.required_check_state([check], {"unit@invalid"})

    def test_required_check_coverage(self):
        passed = {"name": "unit", "status": "completed", "conclusion": "success"}
        self.assertEqual(
            worker.required_check_state([passed], {"unit", "security"}), "checks_missing"
        )
        self.assertEqual(worker.required_check_state([passed], {"unit"}), "checks_passed")
        self.assertEqual(
            worker.required_check_state([dict(passed, conclusion="skipped")], {"unit"}),
            "checks_failed",
        )
        self.assertEqual(
            worker.required_check_state([dict(passed, status="queued")], {"unit"}),
            "checks_pending",
        )

    def test_proposal_check_states(self):
        cases = [
            ([], "checks_missing"),
            ([{"status": "completed", "conclusion": "success"}], "checks_passed"),
            ([{"status": "in_progress", "conclusion": None}], "checks_pending"),
            ([{"status": "completed", "conclusion": "failure"}], "checks_failed"),
            ([{"status": "completed", "conclusion": "skipped"}], "checks_missing"),
        ]
        for checks, expected in cases:
            with patch.object(worker, "gh", return_value={"check_runs": checks}):
                self.assertEqual(worker.proposal_check_state("owner/repo", "a" * 40), expected)

    def test_app_token_refresh(self):
        with (
            patch.multiple(
                worker,
                APP_ID="123",
                INSTALLATION_ID="456",
                APP_KEY="/test/key",
                APP_TOKEN="",
                APP_EXPIRES=0,
            ),
            patch.object(worker.subprocess, "run", return_value=SimpleNamespace(stdout=b"sig")),
            patch.object(
                worker,
                "api",
                return_value={
                    "token": "mock-installation-token",
                    "expires_at": "2099-01-01T00:00:00Z",
                },
            ) as api,
        ):
            self.assertEqual(worker.github_token(), "mock-installation-token")
            self.assertEqual(worker.github_token(), "mock-installation-token")
            api.assert_called_once()

    def test_app_key_option_injection_rejected(self):
        with (
            patch.multiple(
                worker,
                APP_ID="123",
                INSTALLATION_ID="456",
                APP_KEY="-dash-file",
                APP_TOKEN="",
                APP_EXPIRES=0,
            ),
            self.assertRaises(ValueError),
        ):
            worker.github_token()

    def test_history_retention(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(
            worker, "DB", directory + "/jobs.db"
        ):
            worker.prune_history()
            with contextlib.closing(worker.sqlite3.connect(worker.DB)) as conn, conn:
                conn.execute(
                    "INSERT INTO jobs VALUES (?,?,?,?)", ("2000-01-01", "repo", "old", "old")
                )
                conn.execute(
                    "INSERT INTO jobs VALUES (?,?,?,?)", ("9999-01-01", "repo", "new", "new")
                )
            worker.prune_history()
            with contextlib.closing(worker.sqlite3.connect(worker.DB)) as conn:
                self.assertEqual(conn.execute("SELECT status FROM jobs").fetchall(), [("new",)])

    def test_checkout_path_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repo"
            root.mkdir()
            (base / "outside.py").write_text("secret")
            (root / "inside.py").write_text("pass")
            (root / "link.py").symlink_to(base / "outside.py")
            (root / "linked").symlink_to(base, target_is_directory=True)
            self.assertTrue(worker.safe_checkout_path(root, "inside.py"))
            for name in ("../outside.py", "link.py", "linked/outside.py", "missing.py"):
                self.assertFalse(worker.safe_checkout_path(root, name))

    def test_local_git_environment(self):
        env = worker.git_environment("/tmp/example")
        self.assertNotIn("OPENAI_API_KEY", env)
        self.assertNotIn("GITHUB_TOKEN", env)
        self.assertEqual(env["GIT_CONFIG_VALUE_0"], "/dev/null")
        self.assertEqual(env["GIT_CONFIG_VALUE_1"], "never")
        self.assertNotIn("GIT_CONFIG_VALUE_2", env)

    def test_stale_revision_guard(self):
        with patch.object(worker, "gh", return_value={"object": {"sha": "new"}}):
            self.assertFalse(worker.base_is_current("owner/repo", "main", "old"))
            self.assertTrue(worker.base_is_current("owner/repo", "main", "new"))

    def test_api_rejects_unapproved_endpoints_and_control_chars(self):
        with patch("worker.http.client.HTTPSConnection") as conn:
            for url in (
                "file:///etc/passwd",
                "http://api.github.com",
                "https://api.github.com.example.org",
                "https://api.github.com@evil.example",
                "https://api.github.com:443/user",
                "https://api.github.com/user\r\nX-Injected: 1",
            ):
                with self.assertRaises(ValueError):
                    worker.api(url, "test")
            with self.assertRaises(ValueError):
                worker.api("https://api.github.com/user", "bad\ntoken")
            conn.assert_not_called()

    def test_validate_repo_and_ref_names(self):
        for bad_repo in ("", ".", "..", "../evil", "-leading-dash", "a/b"):
            with self.assertRaises(ValueError):
                worker.validate_repo_name(bad_repo)
        worker.validate_repo_name("valid_repo.1")

        for bad_ref in ("", "-evil", "a..b", "a@{0}", "a//b", "a b", "a.lock", "a\x00b"):
            with self.assertRaises(ValueError):
                worker.validate_ref_name(bad_ref)
        worker.validate_ref_name("main")
        worker.validate_ref_name("release/v1.0")

    def test_discovery_filters(self):
        def item(name, **extra):
            return dict(
                {
                    "name": name,
                    "owner": {"login": worker.OWNER},
                    "private": False,
                    "archived": False,
                    "fork": False,
                },
                **extra,
            )

        with (
            patch.object(worker, "ALLOW_PRIVATE", False),
            patch.object(
                worker,
                "gh",
                return_value=[
                    item("ok"),
                    item("private", private=True),
                    item("fork", fork=True),
                    item("old", archived=True),
                    item("other", owner={"login": "different"}),
                ],
            ),
        ):
            self.assertEqual(worker.discover_repos(), ["ok"])

    def test_reviewed_revision(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(
            worker, "DB", directory + "/jobs.db"
        ):
            self.assertFalse(worker.reviewed("sandbox", "a"))
            worker.mark_reviewed("sandbox", "a")
            self.assertTrue(worker.reviewed("sandbox", "a"))
            self.assertFalse(worker.reviewed("sandbox", "b"))
            worker.mark_reviewed("sandbox", "b")
            self.assertFalse(worker.reviewed("sandbox", "a"))

    def test_persistent_cap(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(worker, "DB", directory + "/jobs.db"),
            patch.object(worker, "MAX_DAILY_REQUESTS", 2),
        ):
            self.assertTrue(worker.reserve_request())
            self.assertTrue(worker.reserve_request())
            self.assertFalse(worker.reserve_request())

    def test_private_source_skipped(self):
        with (
            patch.object(worker, "ALLOW_PRIVATE", False),
            patch.object(
                worker,
                "gh",
                return_value={
                    "default_branch": "main",
                    "archived": False,
                    "fork": False,
                    "private": True,
                },
            ) as gh,
            patch.object(worker, "log"),
        ):
            worker.work("sandbox")
            gh.assert_called_once()

    def test_credential_filter(self):
        for secret in (
            "-----BEGIN PRIVATE KEY-----",
            "ghp_" + "A" * 24,
            "github_pat_" + "a" * 24,
            "sk-" + "x" * 24,
            "AKIA" + "A" * 16,
            "ASIA" + "B" * 16,
            "xoxb-1234567890-abcdef",
        ):
            self.assertFalse(worker.safe_source(secret))
        self.assertTrue(worker.safe_source("def example(): pass"))

    def test_invalid_repository_rejected(self):
        with patch.object(worker, "gh") as gh:
            with self.assertRaises(ValueError):
                worker.work("../invalid")
            gh.assert_not_called()

    def test_work_rejects_malformed_model_payload_and_policy_violations(self):
        revision = "c" * 40

        def git(args, cwd=None, env=None):
            if args[1] == "clone":
                Path(args[-1], "main.py").write_text("x = 1\n")
                Path(args[-1], "README.md").write_text("# Doc\n")
            elif args[1] == "rev-parse":
                return revision
            elif args[1] == "ls-files":
                return "main.py\0README.md\0"
            return ""

        def github(path, data=None):
            if "/pulls?" in path:
                return []
            return {"default_branch": "main", "archived": False, "fork": False, "private": False}

        bad_responses = [
            {"choices": []},
            {"choices": [{"message": {"content": "not-json"}}]},
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "summary": "",
                                    "edits": [{"path": "main.py", "old": "x = 1", "new": "x = 2"}],
                                }
                            )
                        }
                    }
                ]
            },
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "summary": "Doc change",
                                    "edits": [
                                        {"path": "README.md", "old": "# Doc", "new": "# New"}
                                    ],
                                }
                            )
                        }
                    }
                ]
            },
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "summary": "Add secret",
                                    "edits": [
                                        {
                                            "path": "main.py",
                                            "old": "x = 1",
                                            "new": f"k = 'ghp_{'A' * 24}'",
                                        }
                                    ],
                                }
                            )
                        }
                    }
                ]
            },
        ]
        for bad in bad_responses:
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.multiple(
                    worker,
                    DB=str(Path(tmp, "jobs.db")),
                    DRY_RUN=True,
                    OWNER="example",
                    MAX_DAILY_REQUESTS=10,
                ),
                patch.object(worker, "run", side_effect=git),
                patch.object(worker, "gh", side_effect=github),
                patch.object(worker, "api", return_value=bad),
                patch.object(worker, "github_token", return_value="mock"),
                patch.object(worker, "log"),
                self.assertRaises(ValueError),
            ):
                worker.work("sandbox")

    def test_scheduled_repos_ordering_and_dedup(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.multiple(worker, DB=str(Path(tmp, "jobs.db")), REPOS=["b", "a", "b", " "]),
        ):
            self.assertEqual(worker.scheduled_repos(), ["b", "a"])
            worker.mark_attempt("b")
            self.assertEqual(worker.scheduled_repos(), ["a", "b"])

    def test_preflight_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = str(Path(tmp, "jobs.db"))
            base_config = {
                "DB": db_path,
                "OWNER": "example",
                "TOKEN": "mock",
                "KEY": "mock",
                "MODEL": "gpt-4.1-mini",
                "REPOS": ["sandbox"],
                "INTERVAL": 300,
                "MAX_DAILY_REQUESTS": 1,
                "APP_ID": "",
            }
            with patch.multiple(worker, **base_config):
                worker.preflight()

            for overrides in (
                {"OWNER": "-bad"},
                {"OWNER": "bad--owner"},
                {"TOKEN": "", "APP_ID": ""},
                {"INTERVAL": 299},
                {"MAX_DAILY_REQUESTS": 0},
                {"REPOS": [" "]},
            ):
                with (
                    patch.multiple(worker, **(base_config | overrides)),
                    self.assertRaises(ValueError),
                ):
                    worker.preflight()


if __name__ == "__main__":
    unittest.main()
