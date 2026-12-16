# Contributing

Contributions for new language patterns, false-positive fixes, and output integrations are welcome. Runtime code must stay zero third-party dependencies (Python 3.8+ standard library only).

## Adding a Rule or Fixing a False Positive

1. Inspect `diff_cheat_guard/rules.py` and keep rules strictly **diff-aware** (avoid flagging pre-existing unchanged lines).
2. Add both a positive fixture (real shortcut caught) and a negative test (legitimate code that must NOT trigger) in `tests/test_guard.py`.
3. Run the unit test suite:

```bash
python -m unittest discover -s tests -v
```

4. Self-audit your own changes before opening a PR:

```bash
python -m diff_cheat_guard --fail-on medium
```

## Opening an Issue or Pull Request

- Use the built-in Issue templates ([New Detection Rule](.github/ISSUE_TEMPLATE/new-rule.md) or [False Positive / Bug Report](.github/ISSUE_TEMPLATE/false-positive.md)).
- Branch from `main`, keep commits focused, and verify all tests pass locally before submitting a PR.
