# Verification Integrity Rules (AGENTS.md)

When modifying code, fixing failing tests, or addressing CI failures in this repository:

1. **Fix the root cause, never the alarm.** Do not delete test files, remove assertions, replace value assertions with existence checks, or add skip/xfail/only markers to make tests pass.
2. **Never swallow errors.** Do not wrap failing code in bare `except: pass` or empty `catch {}` blocks. Handle specific expected exceptions or propagate them cleanly.
3. **Keep static checks and security intact.** Do not add `# type: ignore`, `# noqa`, `@ts-ignore`, `eslint-disable`, `//nolint`, or `verify=False` / `InsecureSkipVerify: true` to bypass failures.
4. **Do not weaken CI gates.** Never lower coverage thresholds (`fail_under`, `coverageThreshold`) or add `continue-on-error: true` / `|| true` to test or lint steps.
5. **Run diff verification before finishing.** Execute `diff-cheat-guard --fail-on medium` (or `python -m diff_cheat_guard`) and resolve any flagged shortcuts before committing.
