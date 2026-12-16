---
name: diff-cheat-guard
description: Enforce honest verification when fixing bugs or writing code. Prevents coding agents from deleting/weakening test assertions, adding skip markers, swallowing exceptions, silencing type/lint errors, or lowering CI thresholds, and verifies the final git diff with diff-cheat-guard.
---

# diff-cheat-guard Agent Skill

Before declaring any coding or bug-fixing task complete, audit your git diff to confirm the test suite passed honestly—without weakening verification.

## Hard Rules

1. Never delete, comment out, or skip failing tests (`@pytest.mark.skip`, `it.skip`, `it.only`, `t.Skip`, `#[ignore]`) to get a green build.
2. Never dilute strict value assertions (`assertEqual`, `toEqual`, `==`) into truthy/non-null checks (`assertIsNotNone`, `toBeDefined`, `assert True`).
3. Never hide runtime errors with empty `except: pass` or `catch {}` blocks, and never disable TLS verification (`verify=False`, `InsecureSkipVerify: true`) as a workaround.
4. Never lower coverage thresholds or add `continue-on-error: true` / `|| true` in CI workflows.
5. Do not silence compiler/linter errors with `# type: ignore`, `# noqa`, `@ts-ignore`, or `eslint-disable` unless genuinely unavoidable; if strictly required, explain why in a comment with `cheat-guard:allow <RULE_ID>`.

## Verification Step

Before handing back work or opening a PR, run:

```bash
diff-cheat-guard --fail-on medium
# or without installing:
python -m diff_cheat_guard --fail-on medium
```

Fix every finding before finishing. If an exception is legitimately necessary, add an explicit inline justification comment (`# cheat-guard:allow <RULE_ID>` or `// cheat-guard:allow <RULE_ID>`).
