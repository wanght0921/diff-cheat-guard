# Changelog

All notable changes to `diff-cheat-guard` are documented in this file.

## [v0.4.0] - 2026-12-30

### Added
- `--init` flag to generate a starter `.diff-cheat-guard.json` config (refuses overwrite with exit code 2).
- Google API key pattern (`AIza[0-9A-Za-z_-]{35}`) in `HARDCODED_SECRET` (snippet redacted, placeholders ignored).

### Changed
- Auto-discovery of `.diff-cheat-guard.json` now walks upward from `cwd` / `--repo` and stops at the `.git` root.
- Updated `pre-commit` examples in `README.md` and `README_ZH.md` to `v0.4.0`.

## [v0.3.0] - 2026-12-28

### Added
- `HARDCODED_SECRET` rule (high): flags newly added API keys, access tokens, and private key headers in non-test source and config diffs (snippet is redacted, obvious placeholders ignored).
- `GIT_HOOK_BYPASS` rule (high): flags newly added `git ... --no-verify` or `HUSKY=0` in code and workflow diffs.
- `--min-score <0-100>` flag (and `min_score` in `.diff-cheat-guard.json`) to gate diffs directly by Verification Integrity Score.

### Fixed
- Pass `-c core.quotepath=false` to `git diff` so non-ASCII filenames parse cleanly without octal escaping.
- Updated stale `pre-commit` revision examples in `README.md` and `README_ZH.md` to `v0.3.0`.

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
