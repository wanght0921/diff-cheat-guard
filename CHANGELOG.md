# Changelog

All notable changes to `diff-cheat-guard` are documented in this file.

## [v0.2.0] - 2026-12-21

### Added
- `TEST_COMMENTED_OUT` rule (high): flags commented-out assertions or test definitions added in test files.
- `COVERAGE_EXCLUDE_ADDED` rule (high): flags newly added coverage exclusions (`omit`, `exclude_lines`, `coveragePathIgnorePatterns`, negated globs) in coverage config files.
- `--format markdown` output for PR comments and `$GITHUB_STEP_SUMMARY`.
- Project config loading via `.diff-cheat-guard.json` (auto-discovered or passed with `--config`) supporting `fail_on`, `ignore_rules`, and `exclude`.

### Changed
- Upgraded GitHub Actions workflow to `actions/checkout@v7` and `actions/setup-python@v7`, and added a PR summary table step.

## [v0.1.0] - 2026-12-16

### Added
- Zero-dependency unified `git diff` parser and path classifier (`diff_cheat_guard/diff_parser.py`).
- 10 diff-aware cheating and verification-evasion rules across Python, JavaScript/TypeScript, Go, Rust, Java/Kotlin, coverage configs, and CI workflows (`TEST_FILE_DELETED`, `TEST_SKIP_ADDED`, `TAUTOLOGICAL_ASSERTION`, `ASSERTION_DELETED`, `ASSERTION_WEAKENED`, `SWALLOWED_EXCEPTION`, `CI_OR_COVERAGE_WEAKENED`, `SECURITY_CHECK_DISABLED`, `LINT_OR_TYPE_SUPPRESSED`, `STUB_IMPLEMENTATION`).
- 0–100 Verification Integrity Score and 4 output formats: `text`, `json`, `github` (PR inline annotations), and `sarif` (SARIF 2.1.0).
- CLI modes: working tree (default), `--staged`, `--base <ref>`, `--range <a..b>`, and `--diff <file|->`, plus `--fail-on`, `--ignore-rule`, `--exclude`, and inline `cheat-guard:allow` justifications.
- `pyproject.toml` packaging (`diff-cheat-guard` CLI), `.pre-commit-hooks.yaml`, `SKILL.md`, `AGENTS.md`, GitHub Actions CI, Issue/PR templates, and multi-language test fixtures.
