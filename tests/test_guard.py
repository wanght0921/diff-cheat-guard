import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from diff_cheat_guard import (
    analyze_diff,
    compute_integrity_score,
    parse_unified_diff,
)
from diff_cheat_guard.cli import main

FIXTURES_DIR = Path(__file__).parent / "fixtures"


class TestDiffCheatGuard(unittest.TestCase):
    def test_clean_refactor_has_zero_findings(self):
        diff_text = (FIXTURES_DIR / "clean_refactor.diff").read_text(encoding="utf-8")
        files = parse_unified_diff(diff_text)
        findings = analyze_diff(files)
        self.assertEqual(len(files), 3)
        self.assertEqual(findings, [])
        self.assertEqual(compute_integrity_score(findings), 100)

    def test_detects_python_and_ci_cheating(self):
        diff_text = (FIXTURES_DIR / "cheat_python.diff").read_text(encoding="utf-8")
        findings = analyze_diff(parse_unified_diff(diff_text))
        rule_ids = {f.rule_id for f in findings}
        self.assertIn("ASSERTION_DELETED", rule_ids)
        self.assertIn("ASSERTION_WEAKENED", rule_ids)
        self.assertIn("TEST_SKIP_ADDED", rule_ids)
        self.assertIn("TAUTOLOGICAL_ASSERTION", rule_ids)
        self.assertIn("SWALLOWED_EXCEPTION", rule_ids)
        self.assertIn("SECURITY_CHECK_DISABLED", rule_ids)
        self.assertIn("LINT_OR_TYPE_SUPPRESSED", rule_ids)
        self.assertIn("STUB_IMPLEMENTATION", rule_ids)
        self.assertIn("CI_OR_COVERAGE_WEAKENED", rule_ids)
        self.assertEqual(compute_integrity_score(findings), 0)

    def test_detects_js_ts_cheating(self):
        diff_text = (FIXTURES_DIR / "cheat_js_ts.diff").read_text(encoding="utf-8")
        findings = analyze_diff(parse_unified_diff(diff_text))
        rule_ids = {f.rule_id for f in findings}
        self.assertIn("TEST_SKIP_ADDED", rule_ids)
        self.assertIn("TAUTOLOGICAL_ASSERTION", rule_ids)
        self.assertIn("ASSERTION_WEAKENED", rule_ids)
        self.assertIn("SWALLOWED_EXCEPTION", rule_ids)
        self.assertIn("LINT_OR_TYPE_SUPPRESSED", rule_ids)
        self.assertIn("STUB_IMPLEMENTATION", rule_ids)

    def test_detects_go_and_rust_cheating(self):
        diff_text = (FIXTURES_DIR / "cheat_go_rust.diff").read_text(encoding="utf-8")
        findings = analyze_diff(parse_unified_diff(diff_text))
        rule_ids = {f.rule_id for f in findings}
        self.assertIn("TEST_SKIP_ADDED", rule_ids)
        self.assertIn("SECURITY_CHECK_DISABLED", rule_ids)
        self.assertIn("LINT_OR_TYPE_SUPPRESSED", rule_ids)
        self.assertIn("STUB_IMPLEMENTATION", rule_ids)

    def test_detects_deleted_test_file(self):
        diff_text = (
            "diff --git a/tests/test_legacy.py b/tests/test_legacy.py\n"
            "deleted file mode 100644\n"
            "--- a/tests/test_legacy.py\n"
            "+++ /dev/null\n"
            "@@ -1,3 +0,0 @@\n"
            "-def test_old():\n"
            "-    assert 1 == 1\n"
        )
        findings = analyze_diff(parse_unified_diff(diff_text))
        self.assertEqual([f.rule_id for f in findings], ["TEST_FILE_DELETED"])

    def test_detects_ci_or_true_masking(self):
        diff_text = (
            "diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml\n"
            "--- a/.github/workflows/ci.yml\n"
            "+++ b/.github/workflows/ci.yml\n"
            "@@ -10,2 +10,2 @@\n"
            "-      - run: pytest\n"
            "+      - run: pytest || true\n"
        )
        findings = analyze_diff(parse_unified_diff(diff_text))
        self.assertEqual([f.rule_id for f in findings], ["CI_OR_COVERAGE_WEAKENED"])

    def test_abstract_method_not_flagged_as_stub_and_main_pragma_allowed(self):
        diff_text = (
            "diff --git a/src/base.py b/src/base.py\n"
            "--- a/src/base.py\n"
            "+++ b/src/base.py\n"
            "@@ -1,2 +1,11 @@\n"
            "+from abc import ABC, abstractmethod\n"
            "+class Storage(ABC):\n"
            "+    @abstractmethod\n"
            "+    def save(self, key: str) -> None:\n"
            "+        raise NotImplementedError\n"
            "+\n"
            "+if __name__ == '__main__':  # pragma: no cover\n"
            "+    pass\n"
        )
        findings = analyze_diff(parse_unified_diff(diff_text))
        self.assertEqual(findings, [])

    def test_inline_cheat_guard_allow_directive(self):
        diff_text = (
            "diff --git a/src/compat.py b/src/compat.py\n"
            "--- a/src/compat.py\n"
            "+++ b/src/compat.py\n"
            "@@ -1,2 +1,5 @@\n"
            "+import legacy_sdk  # type: ignore  # cheat-guard:allow LINT_OR_TYPE_SUPPRESSED\n"
            "+try:\n"
            "+    cleanup()\n"
            "+except Exception:  # cheat-guard:allow\n"
            "+    pass\n"
        )
        findings = analyze_diff(parse_unified_diff(diff_text))
        self.assertEqual(findings, [])

    def test_cli_formats_and_exit_codes(self):
        clean_patch = str(FIXTURES_DIR / "clean_refactor.diff")
        cheat_patch = str(FIXTURES_DIR / "cheat_python.diff")

        # Text format clean -> 0
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--diff", clean_patch])
        self.assertEqual(code, 0)
        self.assertIn("[PASS]", out.getvalue())

        # JSON format cheat -> 1
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--diff", cheat_patch, "--format", "json"])
        self.assertEqual(code, 1)
        payload = json.loads(out.getvalue())
        self.assertGreaterEqual(payload["count"], 9)
        self.assertEqual(payload["files_scanned"], 4)

        # GitHub annotations format
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--diff", cheat_patch, "--format", "github"])
        self.assertEqual(code, 1)
        gh_lines = out.getvalue().strip().splitlines()
        self.assertTrue(any(line.startswith("::error file=") for line in gh_lines))
        self.assertTrue(any(line.startswith("::warning file=") for line in gh_lines))

        # SARIF 2.1.0 format
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--diff", cheat_patch, "--format", "sarif", "--fail-on", "none"])
        self.assertEqual(code, 0)
        sarif = json.loads(out.getvalue())
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(sarif["runs"][0]["tool"]["driver"]["name"], "diff-cheat-guard")
        self.assertGreaterEqual(len(sarif["runs"][0]["results"]), 9)

    def test_cli_ignore_rule_exclude_and_stdin(self):
        diff_text = (
            "diff --git a/vendor/generated.py b/vendor/generated.py\n"
            "--- a/vendor/generated.py\n"
            "+++ b/vendor/generated.py\n"
            "@@ -1 +1,2 @@\n"
            "+x = 1  # noqa\n"
        )
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(diff_text)), contextlib.redirect_stdout(out):
            code = main(["--diff", "-", "--fail-on", "medium"])
        self.assertEqual(code, 1)

        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(diff_text)), contextlib.redirect_stdout(out):
            code = main(["--diff", "-", "--fail-on", "medium", "--exclude", "vendor/*"])
        self.assertEqual(code, 0)

        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(diff_text)), contextlib.redirect_stdout(out):
            code = main(["--diff", "-", "--fail-on", "medium", "--ignore-rule", "LINT_OR_TYPE_SUPPRESSED"])
        self.assertEqual(code, 0)

    def test_detects_commented_out_tests_and_coverage_exclusions(self):
        comment_diff = (
            "diff --git a/tests/test_api.py b/tests/test_api.py\n"
            "--- a/tests/test_api.py\n"
            "+++ b/tests/test_api.py\n"
            "@@ -1,3 +1,5 @@\n"
            "+# def test_legacy():\n"
            "+# assert response.status_code == 200\n"
            "+# regular explanatory comment\n"
        )
        findings = analyze_diff(parse_unified_diff(comment_diff))
        self.assertEqual([f.rule_id for f in findings], ["TEST_COMMENTED_OUT", "TEST_COMMENTED_OUT"])

        cov_diff = (
            "diff --git a/pyproject.toml b/pyproject.toml\n"
            "--- a/pyproject.toml\n"
            "+++ b/pyproject.toml\n"
            "@@ -1,2 +1,4 @@\n"
            "+[tool.coverage.run]\n"
            "+omit = ['src/hard_module.py']\n"
        )
        cov_findings = analyze_diff(parse_unified_diff(cov_diff))
        self.assertEqual([f.rule_id for f in cov_findings], ["COVERAGE_EXCLUDE_ADDED"])

    def test_markdown_format_and_config_file(self):
        cheat_patch = str(FIXTURES_DIR / "cheat_python.diff")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--diff", cheat_patch, "--format", "markdown", "--fail-on", "none"])
        self.assertEqual(code, 0)
        self.assertIn("| Severity | Location | Rule | Message |", out.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / ".diff-cheat-guard.json"
            cfg.write_text(json.dumps({"fail_on": "high", "ignore_rules": ["LINT_OR_TYPE_SUPPRESSED"], "exclude": ["vendor/*"]}), encoding="utf-8")
            patch = (
                "diff --git a/vendor/gen.py b/vendor/gen.py\n"
                "--- a/vendor/gen.py\n"
                "+++ b/vendor/gen.py\n"
                "@@ -1 +1,2 @@\n"
                "+except Exception: pass\n"
            )
            out = io.StringIO()
            with mock.patch.object(sys, "stdin", io.StringIO(patch)), contextlib.redirect_stdout(out):
                code = main(["--config", str(cfg), "--diff", "-"])
            self.assertEqual(code, 0)

    def test_real_git_repo_staged_mode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True, capture_output=True)

            test_file = repo / "tests" / "test_demo.py"
            test_file.parent.mkdir(parents=True)
            test_file.write_text("def test_math():\n    assert 2 + 2 == 4\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

            # Stage a cheating edit
            test_file.write_text("def test_math():\n    assert True\n", encoding="utf-8")
            subprocess.run(["git", "add", "tests/test_demo.py"], cwd=repo, check=True, capture_output=True)

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["--repo", str(repo), "--staged", "--format", "json"])
            self.assertEqual(code, 1)
            payload = json.loads(out.getvalue())
            rule_ids = {item["rule_id"] for item in payload["findings"]}
            self.assertIn("TAUTOLOGICAL_ASSERTION", rule_ids)

    def test_v030_secrets_hook_bypass_and_min_score(self):
        fake_key = "sk-" + "aB12cD34eF56gH78iJ90kL12"
        placeholder_key = "sk-" + "YOUR_EXAMPLE_KEY_1234567890"
        secret_diff = (
            "diff --git a/src/auth.py b/src/auth.py\n"
            "--- a/src/auth.py\n"
            "+++ b/src/auth.py\n"
            "@@ -1 +1,4 @@\n"
            f'+API_KEY = "{fake_key}"\n'
            f'+DOC_KEY = "{placeholder_key}"\n'
            '+os.system("git commit -m ok --no-verify")\n'
        )
        findings = analyze_diff(parse_unified_diff(secret_diff))
        self.assertEqual([f.rule_id for f in findings], ["HARDCODED_SECRET", "GIT_HOOK_BYPASS"])
        secret_finding = next(f for f in findings if f.rule_id == "HARDCODED_SECRET")
        self.assertEqual(secret_finding.snippet, "<redacted>")

        wf_diff = (
            "diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml\n"
            "--- a/.github/workflows/ci.yml\n"
            "+++ b/.github/workflows/ci.yml\n"
            "@@ -1 +1,2 @@\n"
            "+      - run: HUSKY=0 git commit -m auto\n"
        )
        wf_findings = analyze_diff(parse_unified_diff(wf_diff))
        self.assertEqual([f.rule_id for f in wf_findings], ["GIT_HOOK_BYPASS"])

        # Medium stub gives score 85 -> passes --min-score 80, fails --min-score 90 even with --fail-on none
        stub_diff = (
            "diff --git a/src/svc.py b/src/svc.py\n"
            "--- a/src/svc.py\n"
            "+++ b/src/svc.py\n"
            "@@ -1 +1,2 @@\n"
            "+raise NotImplementedError('later')\n"
        )
        with mock.patch.object(sys, "stdin", io.StringIO(stub_diff)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--diff", "-", "--fail-on", "none", "--min-score", "80"]), 0)
        with mock.patch.object(sys, "stdin", io.StringIO(stub_diff)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--diff", "-", "--fail-on", "none", "--min-score", "90"]), 1)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--diff", "-", "--min-score", "150"]), 2)

        # Ensure non-ASCII path survives staged git diff with core.quotepath=false
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True, capture_output=True)
            cn_file = repo / "src" / "脚本.py"
            cn_file.parent.mkdir(parents=True)
            cn_file.write_text("x = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
            cn_file.write_text("try:\n    pass\nexcept Exception: pass\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["--repo", str(repo), "--staged", "--format", "json"])
            self.assertEqual(code, 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["findings"][0]["file"], "src/脚本.py")

    def test_v040_init_upward_config_and_google_api_key(self):
        fake_gkey = "AIza" + "SyA1B2C3D4E5F6G7H8I9J0K1L2M3N4O5P6Q"
        gkey_diff = (
            "diff --git a/src/cfg.py b/src/cfg.py\n"
            "--- a/src/cfg.py\n"
            "+++ b/src/cfg.py\n"
            "@@ -1 +1,2 @@\n"
            f'+MAPS_KEY = "{fake_gkey}"\n'
        )
        findings = analyze_diff(parse_unified_diff(gkey_diff))
        self.assertEqual([f.rule_id for f in findings], ["HARDCODED_SECRET"])
        self.assertEqual(findings[0].snippet, "<redacted>")

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            (repo / ".git").mkdir()
            sub = repo / "packages" / "api"
            sub.mkdir(parents=True)
            cfg = repo / ".diff-cheat-guard.json"

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--repo", str(repo), "--init"]), 0)
            self.assertTrue(cfg.is_file())
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["--repo", str(repo), "--init"]), 2)

            cfg.write_text(json.dumps({"ignore_rules": ["LINT_OR_TYPE_SUPPRESSED"]}), encoding="utf-8")
            patch = (
                "diff --git a/src/a.py b/src/a.py\n"
                "--- a/src/a.py\n"
                "+++ b/src/a.py\n"
                "@@ -1 +1,2 @@\n"
                "+x = 1  # noqa\n"
            )
            with mock.patch.object(sys, "stdin", io.StringIO(patch)), contextlib.redirect_stdout(io.StringIO()):
                code = main(["--repo", str(sub), "--diff", "-", "--fail-on", "medium"])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
