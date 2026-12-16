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


if __name__ == "__main__":
    unittest.main()
