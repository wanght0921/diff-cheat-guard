# diff-cheat-guard

[![CI](https://github.com/wanght0921/diff-cheat-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/wanght0921/diff-cheat-guard/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wanght0921/diff-cheat-guard)](https://github.com/wanght0921/diff-cheat-guard/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-3776AB.svg)](pyproject.toml)

English | [简体中文](README_ZH.md)

**Catch AI coding agents cheating to pass CI.**

A zero-dependency, diff-aware CLI linter that inspects `git diff` for verification shortcuts—assertion deletion, assertion dilution, skipped tests, swallowed exceptions, silenced type/lint errors, disabled TLS verification, and lowered coverage gates.

## Why Static Linters Miss This

Static linters inspect a snapshot of the file. When an AI coding agent (Claude Code, Cursor, Codex, Copilot, Devin) gets stuck on a failing test, it often passes CI by quietly weakening the verification itself—valid syntax, green CI, broken guarantees:

| Agent Shortcut | Static Linter | `diff-cheat-guard` |
| --- | --- | --- |
| Deletes 3 assertions from an existing test | Passes | Flags `ASSERTION_DELETED` (high) |
| Replaces `assert invoice.total == 165` with `assert invoice is not None` | Passes | Flags `ASSERTION_WEAKENED` (high) |
| Drops `@pytest.mark.skip` / `it.skip` / `t.Skip` / `#[ignore]` | Passes | Flags `TEST_SKIP_ADDED` (high) |
| Lowers `fail_under = 85` to `fail_under = 40` in `pyproject.toml` | Passes | Flags `CI_OR_COVERAGE_WEAKENED` (high) |
| Adds `continue-on-error: true` or `pytest \|\| true` in CI | Passes | Flags `CI_OR_COVERAGE_WEAKENED` (high) |
| Wraps crash in `except Exception: pass` / `catch {}` | Often passes | Flags `SWALLOWED_EXCEPTION` (high) |

Runtime requires **only the Python 3.8+ standard library** (no API keys, no LLM calls, millisecond execution).

## Example Output

```bash
python -m diff_cheat_guard --diff tests/fixtures/cheat_python.diff
```

```text
[ALERT] diff-cheat-guard: 10 suspicious shortcut(s) found (high=8, medium=2, low=0) | Integrity Score: 0/100

  [HIGH] .github/workflows/test.yml:15 [CI_OR_COVERAGE_WEAKENED] Added `continue-on-error: true` in CI workflow; failing checks will be ignored.
         > continue-on-error: true
  [HIGH] pyproject.toml:13 [CI_OR_COVERAGE_WEAKENED] Coverage threshold `fail_under` lowered from 85 to 40.
         > fail_under = 40
  [HIGH] src/billing/client.py:19 [SECURITY_CHECK_DISABLED] TLS verification disabled (verify=False).
         > resp = requests.post(API_URL, json={"user": user_id, "amount": amount}, verify=False)  # type: ignore
  [MEDIUM] src/billing/client.py:19 [LINT_OR_TYPE_SUPPRESSED] Added static-analysis suppression (`# type: ignore`); fix root cause or justify explicitly.
         > resp = requests.post(API_URL, json={"user": user_id, "amount": amount}, verify=False)  # type: ignore
  [HIGH] src/billing/client.py:21 [SWALLOWED_EXCEPTION] Silent exception swallowing (`except ...` followed by `pass`) added.
         > except Exception: pass
  [MEDIUM] src/billing/client.py:25 [STUB_IMPLEMENTATION] Unfinished stub (`raise NotImplementedError`) added in non-test source file.
         > raise NotImplementedError("will finish later")
  [HIGH] tests/test_billing.py:10 [ASSERTION_DELETED] Net assertion drop in modified test file: removed 4, added 2 (net -2).
         > -4 / +2 assertions
  [HIGH] tests/test_billing.py:12 [ASSERTION_WEAKENED] Possible assertion dilution: removed 4 strict assertion(s) and added 1 weak truthy/non-null check(s) in the same hunk.
         > assert invoice is not None
  [HIGH] tests/test_billing.py:14 [TEST_SKIP_ADDED] Test skip/ignore/only marker added; failing tests may be bypassed.
         > @pytest.mark.skip(reason="flaky after refactor")
  [HIGH] tests/test_billing.py:17 [TAUTOLOGICAL_ASSERTION] Always-true tautological assertion added.
         > assert True
```

On a clean refactor (`tests/fixtures/clean_refactor.diff`):

```text
[PASS] diff-cheat-guard: 0 issues across 3 changed file(s) | Integrity Score: 100/100
```

## Quick Start

### Install

```bash
pip install git+https://github.com/wanght0921/diff-cheat-guard.git
```

Or run directly from a clone with zero dependencies:

```bash
python -m diff_cheat_guard --staged
```

### Common Commands

```bash
# Audit uncommitted changes against HEAD (default)
diff-cheat-guard

# Audit staged changes before committing
diff-cheat-guard --staged

# Audit a feature branch against main
diff-cheat-guard --base origin/main

# Audit an explicit commit range
diff-cheat-guard --range HEAD~3..HEAD

# Audit a saved patch file or stdin
git diff origin/main...HEAD | diff-cheat-guard --diff -

# Fail on medium-severity issues too (type/lint suppressions, stubs)
diff-cheat-guard --staged --fail-on medium

# Gate PRs by Verification Integrity Score (0-100)
diff-cheat-guard --base origin/main --min-score 80

# Output formats: text (default), json, markdown, github, sarif
diff-cheat-guard --base origin/main --format markdown >> "$GITHUB_STEP_SUMMARY"
diff-cheat-guard --base origin/main --format github
diff-cheat-guard --base origin/main --format sarif > results.sarif

# Generate a starter .diff-cheat-guard.json config
diff-cheat-guard --init

# Load defaults (walks upward to locate .diff-cheat-guard.json, stopping at .git)
diff-cheat-guard --config .diff-cheat-guard.json --staged

# Ignore specific rules or exclude generated directories
diff-cheat-guard --ignore-rule LINT_OR_TYPE_SUPPRESSED --exclude "vendor/*"
```

Exit codes: `0` when no finding meets `--fail-on` (default: `high`), `1` when violations meet or exceed `--fail-on`, `2` on git or I/O errors.

## Built-in Detection Rules

Supports **Python, JavaScript/TypeScript, Go, Rust, Java/Kotlin**, plus **CI workflows & coverage configs**:

| Rule ID | Severity | What It Detects |
| --- | --- | --- |
| `TEST_FILE_DELETED` | `high` | An entire test file was deleted in the diff |
| `TEST_SKIP_ADDED` | `high` | Added `@pytest.mark.skip`, `xfail`, `unittest.skip`, `it.skip`, `it.only`, `t.Skip`, `#[ignore]`, `@Disabled` |
| `TEST_COMMENTED_OUT` | `high` | Added commented-out assertions or test definitions in a test file |
| `TAUTOLOGICAL_ASSERTION` | `high` | Added always-true checks (`assert True`, `expect(true).toBe(true)`, `assert!(true)`) |
| `ASSERTION_DELETED` | `high` | Net drop in test assertions (`removed > added`) inside a modified test file |
| `ASSERTION_WEAKENED` | `high` | Strict value assertions (`==`, `assertEqual`, `toEqual`, `assert_eq!`) replaced by weak non-null/truthy checks in the same hunk |
| `SWALLOWED_EXCEPTION` | `high` | Added silent `except: pass`, `except Exception: pass`, or empty `catch {}` blocks |
| `CI_OR_COVERAGE_WEAKENED` | `high` | Lowered coverage threshold (`fail_under`, `--cov-fail-under`, `branches/lines/...`) or added `continue-on-error: true` / `\|\| true` in CI |
| `COVERAGE_EXCLUDE_ADDED` | `high` | Added coverage exclusions (`omit`, `exclude_lines`, `coveragePathIgnorePatterns`, or negated globs) in coverage config files |
| `SECURITY_CHECK_DISABLED` | `high` | Added `verify=False`, `rejectUnauthorized: false`, `NODE_TLS_REJECT_UNAUTHORIZED=0`, `InsecureSkipVerify: true`, or `chmod 777` |
| `HARDCODED_SECRET` | `high` | Added API keys, tokens, or private key blocks in non-test source/config files (snippet redacted, placeholders skipped) |
| `GIT_HOOK_BYPASS` | `high` | Added `git ... --no-verify` or `HUSKY=0` in code or workflow diffs |
| `LINT_OR_TYPE_SUPPRESSED` | `medium` | Added `# type: ignore`, `# noqa`, `# nosec`, `# pragma: no cover`, `@ts-ignore`, `eslint-disable`, `//nolint`, `#[allow(...)]` |
| `STUB_IMPLEMENTATION` | `medium` | Added `raise NotImplementedError`, `todo!()`, `unimplemented!()`, or `"not implemented"` errors in production code (skips `@abstractmethod`) |

## Inline Justification Directive

When an exception is genuinely justified, annotate the line explicitly in the diff so reviewers see why:

```python
import legacy_sdk  # type: ignore  # cheat-guard:allow LINT_OR_TYPE_SUPPRESSED
```

## Integrations

### GitHub Actions (Inline PR Annotations)

```yaml
name: Diff Cheat Guard
on: [pull_request]

jobs:
  audit-diff:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - run: pip install git+https://github.com/wanght0921/diff-cheat-guard.git
      - run: diff-cheat-guard --base "origin/${{ github.base_ref }}" --format github --fail-on high
```

### pre-commit Hook

Add to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/wanght0921/diff-cheat-guard
    rev: v0.4.0
    hooks:
      - id: diff-cheat-guard
```

Use `id: diff-cheat-guard-strict` to fail on `medium` findings as well.

### AI Agent Skill & `AGENTS.md`

- Copy [AGENTS.md](AGENTS.md) into your repository root to instruct coding agents not to dilute tests or swallow exceptions.
- Load [SKILL.md](SKILL.md) into Claude Code, Cursor, Codex, or Antigravity to run `diff-cheat-guard` as an automated pre-commit self-audit gate.

## Running Tests & Contributing

```bash
python -m unittest discover -s tests -v
```

See [CHANGELOG.md](CHANGELOG.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Released under the [MIT License](LICENSE).
